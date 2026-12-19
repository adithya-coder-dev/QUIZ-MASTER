import hashlib
import json
import random
import re
import time
from flask import current_app
from google import genai
from google.genai import types
from google.genai.errors import APIError
from app.models import db, AIResponseCache, AIUsageLog, utcnow


class GeminiService:
    MAX_QUESTIONS_PER_REQUEST = 15
    MIN_USER_INTERVAL_SECONDS = 3.0
    COOLDOWN_SECONDS = 60.0
    MAX_RETRIES = 2

    # In-process throttle & cooldown state
    _user_last_call = {}
    _cooldown_until = 0.0

    @staticmethod
    def is_configured():
        api_key = current_app.config.get('GEMINI_API_KEY')
        return bool(api_key and api_key.strip() and api_key != 'your_gemini_api_key_here')

    @staticmethod
    def get_client():
        if not GeminiService.is_configured():
            return None
        api_key = current_app.config.get('GEMINI_API_KEY')
        return genai.Client(api_key=api_key)

    @staticmethod
    def estimate_tokens(text):
        if not text:
            return 0
        return max(1, len(str(text)) // 4)

    @staticmethod
    def _extract_json_from_text(text):
        """Extract JSON block from model response (handles markdown code fences)."""
        text = (text or '').strip()
        json_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text)
        if json_match:
            candidate = json_match.group(1).strip()
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                pass

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        start_bracket = text.find('[')
        start_brace = text.find('{')
        if start_bracket != -1 and (start_brace == -1 or start_bracket < start_brace):
            end_bracket = text.rfind(']')
            if end_bracket != -1:
                return json.loads(text[start_bracket:end_bracket + 1])
        elif start_brace != -1:
            end_brace = text.rfind('}')
            if end_brace != -1:
                return json.loads(text[start_brace:end_brace + 1])

        raise ValueError("Could not parse structured JSON from Gemini response.")

    @staticmethod
    def _normalize_question_types(question_types):
        valid = {'single', 'multiple', 'true_false'}
        if not question_types:
            return ['single']
        if isinstance(question_types, str):
            question_types = [question_types]
        cleaned = sorted({qt for qt in question_types if qt in valid})
        return cleaned or ['single']

    @staticmethod
    def _type_instructions(allowed_types):
        rules = []
        if 'single' in allowed_types:
            rules.append('"single": 4 options, 1 true.')
        if 'multiple' in allowed_types:
            rules.append('"multiple": 4 options, 2+ true.')
        if 'true_false' in allowed_types:
            rules.append('"true_false": 2 options ("True","False"), 1 true.')
        return ' '.join(rules)

    @staticmethod
    def _validate_questions(questions_data, default_difficulty, allowed_types):
        if not isinstance(questions_data, list):
            return []

        validated = []
        seen_prompts = set()
        for item in questions_data:
            if not isinstance(item, dict):
                continue
            prompt_text = str(item.get('prompt') or '').strip()
            opts = item.get('options')
            if not prompt_text or not isinstance(opts, list) or len(opts) < 2:
                continue

            norm_prompt = re.sub(r'\s+', ' ', prompt_text.lower())
            if norm_prompt in seen_prompts:
                continue

            q_type = item.get('question_type', allowed_types[0])
            if q_type not in {'single', 'multiple', 'true_false'}:
                q_type = allowed_types[0]

            clean_opts = [
                {
                    'option_text': str(opt.get('option_text', '')).strip(),
                    'is_correct': bool(opt.get('is_correct', False))
                }
                for opt in opts
                if isinstance(opt, dict) and str(opt.get('option_text', '')).strip()
            ]
            if len(clean_opts) < 2:
                continue

            if q_type == 'true_false':
                clean_opts = clean_opts[:2]
                correct_indices = [i for i, o in enumerate(clean_opts) if o['is_correct']]
                if len(correct_indices) != 1:
                    for i, o in enumerate(clean_opts):
                        o['is_correct'] = (i == 0)
            elif q_type == 'single':
                correct_indices = [i for i, o in enumerate(clean_opts) if o['is_correct']]
                if not correct_indices:
                    clean_opts[0]['is_correct'] = True
                elif len(correct_indices) > 1:
                    first = correct_indices[0]
                    for i, o in enumerate(clean_opts):
                        o['is_correct'] = (i == first)
            elif q_type == 'multiple':
                if not any(o['is_correct'] for o in clean_opts):
                    clean_opts[0]['is_correct'] = True

            try:
                marks = float(item.get('marks', 1.0))
                if marks <= 0:
                    marks = 1.0
            except (TypeError, ValueError):
                marks = 1.0

            seen_prompts.add(norm_prompt)
            validated.append({
                'prompt': prompt_text,
                'description': str(item.get('description') or '').strip() or None,
                'question_type': q_type,
                'difficulty': item.get('difficulty', default_difficulty) if item.get('difficulty') in {'easy', 'medium', 'hard'} else default_difficulty,
                'explanation': str(item.get('explanation') or '').strip()[:400],
                'marks': marks,
                'options': clean_opts
            })

        return validated

    @staticmethod
    def _build_cache_key(subject, chapter, topic, difficulty, allowed_types, num_questions, model_name, source_hash=''):
        payload = json.dumps({
            'subject': (subject or '').strip().lower(),
            'chapter': (chapter or '').strip().lower(),
            'topic': (topic or '').strip().lower(),
            'difficulty': difficulty,
            'types': sorted(allowed_types),
            'count': int(num_questions),
            'model': model_name,
            'source': source_hash
        }, sort_keys=True)
        return hashlib.sha256(payload.encode('utf-8')).hexdigest()

    @staticmethod
    def _get_cached(cache_key):
        try:
            entry = AIResponseCache.query.filter_by(cache_key=cache_key).first()
            if entry:
                entry.hit_count += 1
                entry.last_accessed_at = utcnow()
                db.session.commit()
                return json.loads(entry.response_json)
        except Exception:
            db.session.rollback()
        return None

    @staticmethod
    def _store_cache(cache_key, model_name, subject, topic, questions):
        try:
            entry = AIResponseCache.query.filter_by(cache_key=cache_key).first()
            serialized = json.dumps(questions)
            if entry:
                entry.response_json = serialized
                entry.model_name = model_name
                entry.last_accessed_at = utcnow()
            else:
                entry = AIResponseCache(
                    cache_key=cache_key,
                    model_name=model_name,
                    subject=(subject or '')[:100],
                    topic=(topic or '')[:255],
                    response_json=serialized,
                    hit_count=0
                )
                db.session.add(entry)
            db.session.commit()
        except Exception:
            db.session.rollback()

    @staticmethod
    def _log_usage(user_id, operation, model_name, status, cache_hit=False,
                   est_in=0, est_out=0, prov_in=None, prov_out=None,
                   questions_requested=0, questions_returned=0, error_code=None):
        try:
            log = AIUsageLog(
                user_id=user_id,
                operation=operation,
                model_name=model_name,
                status=status,
                cache_hit=cache_hit,
                est_input_tokens=est_in,
                est_output_tokens=est_out,
                provider_input_tokens=prov_in,
                provider_output_tokens=prov_out,
                questions_requested=questions_requested,
                questions_returned=questions_returned,
                error_code=error_code
            )
            db.session.add(log)
            db.session.commit()
        except Exception:
            db.session.rollback()

    @classmethod
    def get_usage_summary(cls, user_id=None, limit=8):
        query = AIUsageLog.query
        if user_id is not None:
            query = query.filter_by(user_id=user_id)
        logs = query.order_by(AIUsageLog.created_at.desc()).all()

        total_requests = len(logs)
        live_calls = sum(1 for l in logs if not l.cache_hit and l.status in ('success', 'failed'))
        successful = sum(1 for l in logs if l.status == 'success')
        failed = sum(1 for l in logs if l.status == 'failed')
        cached = sum(1 for l in logs if l.cache_hit)
        est_in = sum(l.est_input_tokens for l in logs)
        est_out = sum(l.est_output_tokens for l in logs)
        prov_in = sum(l.provider_input_tokens for l in logs if l.provider_input_tokens is not None)
        prov_out = sum(l.provider_output_tokens for l in logs if l.provider_output_tokens is not None)

        return {
            'total_requests': total_requests,
            'live_calls': live_calls,
            'successful': successful,
            'failed': failed,
            'cached': cached,
            'est_input_tokens': est_in,
            'est_output_tokens': est_out,
            'provider_input_tokens': prov_in,
            'provider_output_tokens': prov_out,
            'recent_activity': logs[:limit]
        }

    @staticmethod
    def _extract_retry_after(exc):
        msg = str(exc)
        match = re.search(r'retry[-_ ]?after[\s:=]+(\d+(?:\.\d+)?)', msg, re.IGNORECASE)
        if match:
            return min(30.0, float(match.group(1)))
        return None

    @staticmethod
    def _is_quota_exhausted(msg):
        lower_msg = msg.lower()
        return ('quota' in lower_msg and ('exceeded' in lower_msg or 'limit: 0' in lower_msg)) or 'resource_exhausted' in lower_msg

    @staticmethod
    def _is_retryable_error(exc):
        msg = str(exc)
        lower_msg = msg.lower()
        if 'api_key_invalid' in lower_msg or 'api key not valid' in lower_msg or '401' in msg or '403' in msg or '404' in msg:
            return False
        if GeminiService._is_quota_exhausted(msg) and 'limit: 0' in lower_msg:
            return False
        return ('429' in msg or '503' in msg or 'timeout' in lower_msg or 'timed out' in lower_msg
                or 'connection' in lower_msg or 'unavailable' in lower_msg)

    @staticmethod
    def _format_api_error(exc):
        msg = str(exc)
        lower_msg = msg.lower()
        if '429' in msg or 'resource_exhausted' in lower_msg or 'quota' in lower_msg or 'rate limit' in lower_msg:
            return {
                'success': False,
                'error': 'RATE_LIMIT_EXCEEDED',
                'message': 'Google Gemini API rate limit or quota exceeded. Please wait a moment and try again.'
            }
        if 'api_key_invalid' in lower_msg or 'api key not valid' in lower_msg or '401' in msg or '403' in msg:
            return {
                'success': False,
                'error': 'INVALID_API_KEY',
                'message': 'Google Gemini API key is invalid or unauthorized. Please verify GEMINI_API_KEY in .env.'
            }
        if 'timeout' in lower_msg or 'timed out' in lower_msg or 'connection' in lower_msg:
            return {
                'success': False,
                'error': 'NETWORK_ERROR',
                'message': 'Network or timeout error communicating with Google Gemini API. Please retry.'
            }
        return {
            'success': False,
            'error': 'GEMINI_API_ERROR',
            'message': f"Google Gemini API error: {msg}"
        }

    @classmethod
    def _check_cooldown_and_throttle(cls, user_id):
        now = time.monotonic()
        if now < cls._cooldown_until:
            wait_sec = int(cls._cooldown_until - now) + 1
            return {
                'success': False,
                'error': 'COOLDOWN_ACTIVE',
                'message': f'AI generation is in a {wait_sec}s cooldown after a quota/rate-limit error. Please wait before retrying.'
            }
        if user_id is not None:
            last = cls._user_last_call.get(user_id, 0.0)
            elapsed = now - last
            if elapsed < cls.MIN_USER_INTERVAL_SECONDS:
                return {
                    'success': False,
                    'error': 'THROTTLED',
                    'message': 'Please wait a few seconds between consecutive AI generation requests.'
                }
            cls._user_last_call[user_id] = now
        return None

    @classmethod
    def _call_gemini_with_retry(cls, client, model_name, prompt, max_output_tokens=2048, json_mode=True):
        config_kwargs = {
            'max_output_tokens': max_output_tokens,
            'temperature': 0.4,
        }
        if json_mode:
            config_kwargs['response_mime_type'] = 'application/json'
        gen_config = types.GenerateContentConfig(**config_kwargs)

        last_exc = None
        for attempt in range(cls.MAX_RETRIES + 1):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=gen_config
                )
                prov_in = None
                prov_out = None
                usage = getattr(response, 'usage_metadata', None)
                if usage is not None:
                    prov_in = getattr(usage, 'prompt_token_count', None)
                    prov_out = getattr(usage, 'candidates_token_count', None)
                return response.text or '', prov_in, prov_out
            except Exception as exc:
                last_exc = exc
                if cls._is_quota_exhausted(str(exc)):
                    cls._cooldown_until = time.monotonic() + cls.COOLDOWN_SECONDS
                if attempt < cls.MAX_RETRIES and cls._is_retryable_error(exc):
                    retry_after = cls._extract_retry_after(exc)
                    delay = retry_after if retry_after is not None else (1.0 * (2 ** attempt) + random.uniform(0.1, 0.5))
                    time.sleep(min(delay, 10.0))
                    continue
                raise last_exc

    @staticmethod
    def select_relevant_chunks(extracted_text, focus_query='', max_chars=12000):
        """Chunk large PDF text and pick the most relevant sections to minimize tokens."""
        text = (extracted_text or '').strip()
        if len(text) <= max_chars:
            return text

        chunk_size = 2000
        chunks = [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]
        keywords = {w.lower() for w in re.findall(r'[a-zA-Z]{3,}', focus_query or '')}

        if not keywords:
            return '\n\n'.join(chunks[:max_chars // chunk_size])[:max_chars]

        scored = []
        for idx, chunk in enumerate(chunks):
            lower_chunk = chunk.lower()
            score = sum(lower_chunk.count(kw) for kw in keywords)
            scored.append((score, idx, chunk))

        scored.sort(key=lambda x: (-x[0], x[1]))
        selected = []
        total_len = 0
        for _, idx, chunk in scored:
            if total_len + len(chunk) > max_chars:
                break
            selected.append((idx, chunk))
            total_len += len(chunk)

        selected.sort(key=lambda x: x[0])
        return '\n\n'.join(c for _, c in selected)

    @classmethod
    def generate_questions_from_topic(cls, topic, subject, difficulty='medium', num_questions=5,
                                      chapter=None, question_types=None, force_refresh=False, user_id=None):
        if not cls.is_configured():
            return {
                'success': False,
                'error': 'API_KEY_NOT_CONFIGURED',
                'message': 'Google Gemini API key is not configured. Please add GEMINI_API_KEY to your environment or .env file.'
            }

        num_questions = min(max(int(num_questions or 5), 1), cls.MAX_QUESTIONS_PER_REQUEST)
        allowed_types = cls._normalize_question_types(question_types)
        model_name = current_app.config.get('GEMINI_MODEL', 'gemini-3.5-flash-lite')
        cache_key = cls._build_cache_key(subject, chapter, topic, difficulty, allowed_types, num_questions, model_name)

        if not force_refresh:
            cached_questions = cls._get_cached(cache_key)
            if cached_questions:
                cls._log_usage(
                    user_id=user_id, operation='topic_gen', model_name=model_name,
                    status='cached', cache_hit=True, questions_requested=num_questions,
                    questions_returned=len(cached_questions)
                )
                return {
                    'success': True,
                    'questions': cached_questions,
                    'count': len(cached_questions),
                    'cached': True
                }

        guard_err = cls._check_cooldown_and_throttle(user_id)
        if guard_err:
            cls._log_usage(
                user_id=user_id, operation='topic_gen', model_name=model_name,
                status='throttled', questions_requested=num_questions, error_code=guard_err['error']
            )
            return guard_err

        client = cls.get_client()
        type_rules = cls._type_instructions(allowed_types)
        chapter_part = f" | Chapter: {chapter}" if chapter else ""

        def _build_prompt(count_needed, avoid_prompts=None):
            avoid_str = ''
            if avoid_prompts:
                avoid_str = '\nAvoid repeating: ' + '; '.join(p[:60] for p in avoid_prompts[:6])
            return (
                f'Generate {count_needed} unique assessment questions.\n'
                f'Subject: {subject}{chapter_part} | Topic: {topic} | Difficulty: {difficulty}\n'
                f'Types: {type_rules}\n'
                f'Keep explanations concise (1-2 sentences). Return ONLY a JSON array matching:\n'
                f'[{{"prompt":"...","question_type":"{allowed_types[0]}","difficulty":"{difficulty}",'
                f'"explanation":"...","marks":1.0,"options":[{{"option_text":"...","is_correct":true}},{{"option_text":"...","is_correct":false}}]}}]'
                f'{avoid_str}'
            )

        prompt = _build_prompt(num_questions)
        est_in = cls.estimate_tokens(prompt)
        total_prov_in = 0
        total_prov_out = 0
        has_prov = False

        try:
            raw_text, p_in, p_out = cls._call_gemini_with_retry(
                client, model_name, prompt, max_output_tokens=min(3072, max(800, num_questions * 240))
            )
            if p_in is not None:
                total_prov_in += p_in
                has_prov = True
            if p_out is not None:
                total_prov_out += p_out

            questions_data = cls._extract_json_from_text(raw_text)
            validated = cls._validate_questions(questions_data, difficulty, allowed_types)

            # Intelligent single top-up if batch returned fewer than requested
            if 0 < len(validated) < num_questions:
                missing = num_questions - len(validated)
                topup_prompt = _build_prompt(missing, [q['prompt'] for q in validated])
                est_in += cls.estimate_tokens(topup_prompt)
                try:
                    raw_topup, tp_in, tp_out = cls._call_gemini_with_retry(
                        client, model_name, topup_prompt, max_output_tokens=max(500, missing * 240)
                    )
                    if tp_in is not None:
                        total_prov_in += tp_in
                    if tp_out is not None:
                        total_prov_out += tp_out
                    extra = cls._validate_questions(cls._extract_json_from_text(raw_topup), difficulty, allowed_types)
                    existing_norms = {re.sub(r'\s+', ' ', q['prompt'].lower()) for q in validated}
                    for item in extra:
                        norm = re.sub(r'\s+', ' ', item['prompt'].lower())
                        if norm not in existing_norms:
                            validated.append(item)
                            existing_norms.add(norm)
                except Exception:
                    pass  # Keep already-validated partial batch

            validated = validated[:num_questions]
            if not validated:
                cls._log_usage(
                    user_id=user_id, operation='topic_gen', model_name=model_name,
                    status='failed', est_in=est_in, questions_requested=num_questions, error_code='EMPTY_RESPONSE'
                )
                return {
                    'success': False,
                    'error': 'EMPTY_RESPONSE',
                    'message': 'Failed to validate generated questions. Please retry.'
                }

            est_out = cls.estimate_tokens(json.dumps(validated))
            cls._store_cache(cache_key, model_name, subject, topic, validated)
            cls._log_usage(
                user_id=user_id, operation='topic_gen', model_name=model_name,
                status='success', cache_hit=False, est_in=est_in, est_out=est_out,
                prov_in=total_prov_in if has_prov else None,
                prov_out=total_prov_out if has_prov else None,
                questions_requested=num_questions, questions_returned=len(validated)
            )
            return {
                'success': True,
                'questions': validated,
                'count': len(validated),
                'cached': False
            }

        except APIError as e:
            err = cls._format_api_error(e)
            cls._log_usage(
                user_id=user_id, operation='topic_gen', model_name=model_name,
                status='failed', est_in=est_in, questions_requested=num_questions, error_code=err['error']
            )
            return err
        except Exception as e:
            if cls._is_retryable_error(e) or cls._is_quota_exhausted(str(e)) or 'api_key' in str(e).lower():
                err = cls._format_api_error(e)
            else:
                err = {
                    'success': False,
                    'error': 'GENERATION_FAILED',
                    'message': f"Failed to generate questions: {str(e)}"
                }
            cls._log_usage(
                user_id=user_id, operation='topic_gen', model_name=model_name,
                status='failed', est_in=est_in, questions_requested=num_questions, error_code=err['error']
            )
            return err

    @classmethod
    def generate_questions_from_document_text(cls, extracted_text, subject, difficulty='medium', num_questions=5,
                                              chapter=None, question_types=None, force_refresh=False,
                                              user_id=None, source_hash=''):
        if not cls.is_configured():
            return {
                'success': False,
                'error': 'API_KEY_NOT_CONFIGURED',
                'message': 'Google Gemini API key is not configured. Please add GEMINI_API_KEY to your environment or .env file.'
            }

        if not extracted_text or len(extracted_text.strip()) < 50:
            return {
                'success': False,
                'error': 'INSUFFICIENT_TEXT',
                'message': 'The extracted document text is too short or empty to generate questions.'
            }

        num_questions = min(max(int(num_questions or 5), 1), cls.MAX_QUESTIONS_PER_REQUEST)
        allowed_types = cls._normalize_question_types(question_types)
        model_name = current_app.config.get('GEMINI_MODEL', 'gemini-3.5-flash-lite')
        doc_hash = source_hash or hashlib.sha256(extracted_text[:5000].encode('utf-8')).hexdigest()
        cache_key = cls._build_cache_key(subject, chapter, 'pdf_doc', difficulty, allowed_types, num_questions, model_name, doc_hash)

        if not force_refresh:
            cached_questions = cls._get_cached(cache_key)
            if cached_questions:
                cls._log_usage(
                    user_id=user_id, operation='pdf_gen', model_name=model_name,
                    status='cached', cache_hit=True, questions_requested=num_questions,
                    questions_returned=len(cached_questions)
                )
                return {
                    'success': True,
                    'questions': cached_questions,
                    'count': len(cached_questions),
                    'cached': True
                }

        guard_err = cls._check_cooldown_and_throttle(user_id)
        if guard_err:
            cls._log_usage(
                user_id=user_id, operation='pdf_gen', model_name=model_name,
                status='throttled', questions_requested=num_questions, error_code=guard_err['error']
            )
            return guard_err

        relevant_text = cls.select_relevant_chunks(extracted_text, focus_query=f"{subject} {chapter or ''}", max_chars=12000)
        client = cls.get_client()
        type_rules = cls._type_instructions(allowed_types)
        chapter_part = f" | Chapter: {chapter}" if chapter else ""

        prompt = (
            f'Generate {num_questions} assessment questions strictly from the source text below.\n'
            f'Subject: {subject}{chapter_part} | Difficulty: {difficulty}\n'
            f'Types: {type_rules}\n'
            f'Keep explanations concise (1-2 sentences). Return ONLY a JSON array matching:\n'
            f'[{{"prompt":"...","question_type":"{allowed_types[0]}","difficulty":"{difficulty}",'
            f'"explanation":"...","marks":1.0,"options":[{{"option_text":"...","is_correct":true}},{{"option_text":"...","is_correct":false}}]}}]\n\n'
            f'SOURCE:\n"""\n{relevant_text}\n"""'
        )
        est_in = cls.estimate_tokens(prompt)

        try:
            raw_text, p_in, p_out = cls._call_gemini_with_retry(
                client, model_name, prompt, max_output_tokens=min(3072, max(800, num_questions * 240))
            )
            questions_data = cls._extract_json_from_text(raw_text)
            validated = cls._validate_questions(questions_data, difficulty, allowed_types)[:num_questions]

            if not validated:
                cls._log_usage(
                    user_id=user_id, operation='pdf_gen', model_name=model_name,
                    status='failed', est_in=est_in, questions_requested=num_questions, error_code='EMPTY_RESPONSE'
                )
                return {
                    'success': False,
                    'error': 'EMPTY_RESPONSE',
                    'message': 'No valid questions could be extracted from this document. Please retry.'
                }

            est_out = cls.estimate_tokens(json.dumps(validated))
            cls._store_cache(cache_key, model_name, subject, f'PDF: {chapter or subject}', validated)
            cls._log_usage(
                user_id=user_id, operation='pdf_gen', model_name=model_name,
                status='success', cache_hit=False, est_in=est_in, est_out=est_out,
                prov_in=p_in, prov_out=p_out,
                questions_requested=num_questions, questions_returned=len(validated)
            )
            return {
                'success': True,
                'questions': validated,
                'count': len(validated),
                'cached': False
            }

        except APIError as e:
            err = cls._format_api_error(e)
            cls._log_usage(
                user_id=user_id, operation='pdf_gen', model_name=model_name,
                status='failed', est_in=est_in, questions_requested=num_questions, error_code=err['error']
            )
            return err
        except Exception as e:
            err = {
                'success': False,
                'error': 'GENERATION_FAILED',
                'message': f"Document question generation failed: {str(e)}"
            }
            cls._log_usage(
                user_id=user_id, operation='pdf_gen', model_name=model_name,
                status='failed', est_in=est_in, questions_requested=num_questions, error_code=err['error']
            )
            return err

    @classmethod
    def regenerate_single_question(cls, topic, subject, difficulty='medium', chapter=None,
                                   question_type='single', previous_prompt=None, user_id=None):
        """Regenerate a single distinct question without using cached response."""
        avoid_clause = f" Avoid repeating: {previous_prompt[:80]}" if previous_prompt else ""
        res = cls.generate_questions_from_topic(
            topic=f"{topic}.{avoid_clause}",
            subject=subject,
            difficulty=difficulty,
            num_questions=1,
            chapter=chapter,
            question_types=[question_type],
            force_refresh=True,
            user_id=user_id
        )
        if res.get('success') and res.get('questions'):
            return {'success': True, 'question': res['questions'][0]}
        return res

    @classmethod
    def generate_explanation_for_question(cls, prompt_text, options_list, correct_option_text, user_id=None):
        if not cls.is_configured():
            return {
                'success': False,
                'error': 'API_KEY_NOT_CONFIGURED',
                'message': 'Google Gemini API key is not configured.'
            }

        guard_err = cls._check_cooldown_and_throttle(user_id)
        if guard_err:
            return guard_err

        client = cls.get_client()
        model_name = current_app.config.get('GEMINI_MODEL', 'gemini-3.5-flash-lite')
        prompt = (
            f"Explain concisely in 2 short paragraphs why '{correct_option_text}' is correct "
            f"and why distractors ({', '.join(options_list)}) are wrong.\nQuestion: {prompt_text}"
        )
        est_in = cls.estimate_tokens(prompt)
        try:
            text, p_in, p_out = cls._call_gemini_with_retry(
                client, model_name, prompt, max_output_tokens=400, json_mode=False
            )
            cls._log_usage(
                user_id=user_id, operation='explain', model_name=model_name,
                status='success', est_in=est_in, est_out=cls.estimate_tokens(text),
                prov_in=p_in, prov_out=p_out
            )
            return {'success': True, 'explanation': text.strip()}
        except Exception as e:
            err = cls._format_api_error(e)
            cls._log_usage(
                user_id=user_id, operation='explain', model_name=model_name,
                status='failed', est_in=est_in, error_code=err['error']
            )
            return err

    @classmethod
    def suggest_quiz_improvements(cls, quiz_title, subject, question_prompts):
        if not cls.is_configured():
            return {
                'success': False,
                'error': 'API_KEY_NOT_CONFIGURED',
                'message': 'Google Gemini API key is not configured.'
            }

        client = cls.get_client()
        model_name = current_app.config.get('GEMINI_MODEL', 'gemini-3.5-flash-lite')
        prompt = (
            f'Review quiz "{quiz_title}" ({subject}). Topics: {"; ".join(question_prompts[:10])}. '
            f'Return JSON: {{"difficulty_recommendation":"...","missing_topics":["..."],"suggested_description":"..."}}'
        )
        try:
            text, _, _ = cls._call_gemini_with_retry(client, model_name, prompt, max_output_tokens=400, json_mode=True)
            data = cls._extract_json_from_text(text)
            return {'success': True, 'suggestions': data}
        except Exception as e:
            return {'success': False, 'message': str(e)}
