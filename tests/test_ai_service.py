from app.services.gemini_service import GeminiService

def test_unconfigured_api_key(app):
    with app.app_context():
        # Ensure API key is empty
        app.config['GEMINI_API_KEY'] = ''
        assert GeminiService.is_configured() is False

        res = GeminiService.generate_questions_from_topic('Photosynthesis', 'Biology')
        assert res['success'] is False
        assert res['error'] == 'API_KEY_NOT_CONFIGURED'
        assert 'GEMINI_API_KEY' in res['message']

def test_json_extractor_handles_code_fences():
    fenced_text = """
Here are the generated assessment questions:
```json
[
  {
    "prompt": "What is the boiling point of pure water at sea level?",
    "description": null,
    "question_type": "single",
    "difficulty": "easy",
    "explanation": "Pure water boils at 100 degrees Celsius under standard atmospheric pressure.",
    "marks": 1.0,
    "options": [
      {"option_text": "100 °C", "is_correct": true},
      {"option_text": "90 °C", "is_correct": false},
      {"option_text": "110 °C", "is_correct": false},
      {"option_text": "120 °C", "is_correct": false}
    ]
  }
]
```
Please let me know if you need more.
"""
    parsed = GeminiService._extract_json_from_text(fenced_text)
    assert isinstance(parsed, list)
    assert len(parsed) == 1
    assert parsed[0]['prompt'] == "What is the boiling point of pure water at sea level?"
    assert parsed[0]['options'][0]['is_correct'] is True
