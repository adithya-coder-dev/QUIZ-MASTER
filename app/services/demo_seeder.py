import json
import random
from datetime import datetime, timedelta, timezone
from app.models import (
    db, Role, User, Quiz, Question, QuestionOption, QuestionBank,
    QuizAttempt, StudentAnswer, QuizResult, AuditLog, Notification
)

DEMO_ADMIN_PASSWORD = "DemoAdmin2026!"
DEMO_TEACHER_PASSWORD = "DemoTeacher2026!"
DEMO_STUDENT_PASSWORD = "DemoStudent2026!"

DEMO_TEACHERS = [
    ("demo_teacher_1", "maya.lin@demo.quizmaster.edu", "Dr. Maya Lin"),
    ("demo_teacher_2", "liam.carter@demo.quizmaster.edu", "Prof. Liam Carter"),
    ("demo_teacher_3", "priya.nair@demo.quizmaster.edu", "Dr. Priya Nair"),
    ("demo_teacher_4", "ethan.brooks@demo.quizmaster.edu", "Prof. Ethan Brooks"),
    ("demo_teacher_5", "sofia.alvarez@demo.quizmaster.edu", "Dr. Sofia Alvarez"),
]

DEMO_STUDENT_NAMES = [
    "Aarav Sharma", "Olivia Bennett", "Noah Patel", "Emma Rodriguez", "Lucas Kim",
    "Mia Thompson", "Benjamin Lee", "Charlotte Davis", "Elijah Martinez", "Amelia Wilson",
    "James Anderson", "Harper Nguyen", "William Garcia", "Evelyn Clark", "Alexander Wright",
    "Abigail Hall", "Daniel Young", "Emily King", "Matthew Scott", "Elizabeth Green",
    "Henry Adams", "Sofia Baker", "Sebastian Nelson", "Avery Hill", "Jack Ramirez",
    "Scarlett Campbell", "Owen Mitchell", "Grace Roberts", "Samuel Turner", "Chloe Phillips",
]

# 8 Subjects & 20 Chapters with realistic subject-specific question banks
CURRICULUM = {
    "Python Programming": {
        "chapters": [
            "Variables & Control Flow",
            "Functions & Modules",
            "OOP & File Handling",
        ],
        "questions": [
            ("Which keyword defines a function in Python?", "single", [("def", True), ("function", False), ("func", False), ("define", False)], "Python uses the 'def' keyword to declare functions."),
            ("What is the output type of range(5) in Python 3?", "single", [("range object", True), ("list", False), ("tuple", False), ("set", False)], "In Python 3, range() returns an immutable lazy sequence of type range."),
            ("Python lists are immutable sequences.", "true_false", [("True", False), ("False", True)], "Lists in Python are mutable; tuples are immutable."),
            ("Which data structures in Python are mutable?", "multiple", [("list", True), ("dict", True), ("tuple", False), ("str", False)], "Lists and dictionaries can be modified in place, unlike tuples and strings."),
            ("What does the 'with' statement ensure when opening a file?", "single", [("Automatic file closing via context manager", True), ("Faster disk writes", False), ("Binary encoding by default", False), ("Read-only locking", False)], "The 'with' statement invokes __enter__ and __exit__ to close resources safely."),
            ("Which method initializes a newly created class instance in Python?", "single", [("__init__", True), ("__new__", False), ("__start__", False), ("__self__", False)], "__init__ acts as the instance initializer in Python classes."),
            ("What does *args allow in a Python function signature?", "single", [("Variable number of positional arguments", True), ("Variable keyword arguments", False), ("Pointer dereferencing", False), ("Required type annotations", False)], "*args collects extra positional arguments into a tuple."),
            ("Dictionaries in Python 3.7+ preserve insertion order.", "true_false", [("True", True), ("False", False)], "Insertion order preservation became part of the Python language specification in 3.7."),
            ("Which keyword raises an exception manually in Python?", "single", [("raise", True), ("throw", False), ("except", False), ("error", False)], "Python uses 'raise' to trigger exceptions explicitly."),
            ("What is the result of [x*2 for x in range(3)]?", "single", [("[0, 2, 4]", True), ("[2, 4, 6]", False), ("[0, 1, 2]", False), ("[1, 2, 3]", False)], "range(3) yields 0, 1, 2, which multiply by 2 to [0, 2, 4]."),
            ("Which built-in function returns both index and value during iteration?", "single", [("enumerate()", True), ("zip()", False), ("map()", False), ("iter()", False)], "enumerate() yields (index, item) pairs."),
        ],
    },
    "Java Programming": {
        "chapters": [
            "Core Syntax & OOP",
            "Collections & Generics",
            "Exception Handling & Threads",
        ],
        "questions": [
            ("Which keyword prevents a Java class from being subclassed?", "single", [("final", True), ("static", False), ("abstract", False), ("private", False)], "Declaring a class 'final' disallows inheritance."),
            ("Which Java collection guarantees unique elements with no guaranteed order?", "single", [("HashSet", True), ("ArrayList", False), ("LinkedList", False), ("Vector", False)], "HashSet stores unique elements backed by a hash table."),
            ("In Java, an interface can extend multiple interfaces.", "true_false", [("True", True), ("False", False)], "Java supports multiple interface inheritance using 'extends'."),
            ("Which are checked exceptions in Java?", "multiple", [("IOException", True), ("SQLException", True), ("NullPointerException", False), ("ArithmeticException", False)], "IOException and SQLException inherit from Exception (not RuntimeException), making them checked."),
            ("What is the entry point method signature for a standard Java application?", "single", [("public static void main(String[] args)", True), ("private void main()", False), ("public int main(String args)", False), ("static void start(String[] args)", False)], "The JVM invokes public static void main(String[] args)."),
            ("Which interface must a class implement to define a thread task without extending Thread?", "single", [("Runnable", True), ("Serializable", False), ("Comparable", False), ("Cloneable", False)], "Runnable defines the run() method executed by a Thread."),
            ("What does the 'synchronized' keyword prevent in multithreaded Java?", "single", [("Concurrent race conditions on shared state", True), ("Garbage collection", False), ("Class loading", False), ("Method overloading", False)], "synchronized enforces mutual exclusion via intrinsic monitor locks."),
            ("Java supports operator overloading for user-defined classes.", "true_false", [("True", False), ("False", True)], "Java intentionally omits user-defined operator overloading."),
            ("Which Map implementation maintains keys in sorted natural order?", "single", [("TreeMap", True), ("HashMap", False), ("WeakHashMap", False), ("ConcurrentHashMap", False)], "TreeMap implements NavigableMap using a Red-Black tree."),
            ("Which block always executes after try/catch regardless of exception occurrence?", "single", [("finally", True), ("final", False), ("finalize", False), ("catchall", False)], "The finally block runs unless the JVM exits abruptly."),
            ("What does JVM stand for?", "single", [("Java Virtual Machine", True), ("Java Variable Manager", False), ("Joint Virtual Module", False), ("Java Version Monitor", False)], "JVM executes compiled Java bytecode."),
        ],
    },
    "Database Management Systems": {
        "chapters": [
            "Relational Model & ER Diagrams",
            "SQL & Joins",
            "Normalization & Transactions",
        ],
        "questions": [
            ("Which normal form eliminates transitive dependencies of non-key attributes?", "single", [("3NF", True), ("1NF", False), ("2NF", False), ("UNF", False)], "Third Normal Form (3NF) removes transitive functional dependencies."),
            ("What does the 'A' in ACID transactions stand for?", "single", [("Atomicity", True), ("Availability", False), ("Authorization", False), ("Aggregation", False)], "Atomicity guarantees all-or-nothing execution of a transaction."),
            ("A primary key column can contain NULL values.", "true_false", [("True", False), ("False", True)], "Entity integrity requires primary key values to be unique and non-NULL."),
            ("Which SQL clauses filter rows or groups?", "multiple", [("WHERE", True), ("HAVING", True), ("ORDER BY", False), ("DISTINCT", False)], "WHERE filters individual rows; HAVING filters grouped aggregates."),
            ("Which JOIN returns all rows from the left table and matching rows from the right?", "single", [("LEFT OUTER JOIN", True), ("INNER JOIN", False), ("CROSS JOIN", False), ("RIGHT JOIN", False)], "LEFT OUTER JOIN preserves unmatched rows from the left relation."),
            ("Which data structure is most commonly used for database indexes?", "single", [("B+ Tree", True), ("Stack", False), ("Linked List", False), ("Min-Heap", False)], "B+ Trees support efficient point lookups and range scans on disk."),
            ("What is a foreign key?", "single", [("An attribute referencing a primary/unique key in another table", True), ("An encrypted password column", False), ("A temporary view name", False), ("An auto-increment sequence", False)], "Foreign keys enforce referential integrity between relations."),
            ("SQL COUNT(*) includes rows with NULL values in non-key columns.", "true_false", [("True", True), ("False", False)], "COUNT(*) counts rows rather than non-NULL column values."),
            ("Which SQL command removes all rows from a table without logging individual row deletions?", "single", [("TRUNCATE", True), ("DROP", False), ("ALTER", False), ("UPDATE", False)], "TRUNCATE deallocates table data pages rapidly while keeping schema."),
            ("Which isolation anomaly occurs when a transaction reads uncommitted changes from another?", "single", [("Dirty Read", True), ("Phantom Read", False), ("Lost Update", False), ("Deadlock", False)], "A dirty read observes uncommitted data that may later roll back."),
        ],
    },
    "Operating Systems": {
        "chapters": [
            "Process Scheduling",
            "Deadlocks & Synchronization",
            "Memory Management",
        ],
        "questions": [
            ("Which CPU scheduling algorithm can cause starvation for long processes?", "single", [("Shortest Job First (SJF)", True), ("Round Robin", False), ("FCFS", False), ("Multilevel Feedback with aging", False)], "SJF prioritizes short jobs, potentially starving long processes."),
            ("Which four conditions must hold simultaneously for a deadlock to occur?", "multiple", [("Mutual Exclusion", True), ("Hold and Wait", True), ("Preemption Allowed", False), ("Circular Wait", True)], "Coffman's 4 conditions are Mutual Exclusion, Hold & Wait, No Preemption, and Circular Wait."),
            ("A thread shares code, data, and open files with other threads in the same process.", "true_false", [("True", True), ("False", False)], "Threads share process address space while maintaining separate registers and stacks."),
            ("What is thrashing in virtual memory systems?", "single", [("Excessive paging causing CPU utilization to plummet", True), ("Overclocking the CPU", False), ("Fragmenting disk sectors", False), ("Clearing the TLB cache", False)], "Thrashing occurs when working sets exceed physical RAM."),
            ("Which page replacement algorithm is optimal in theory but impossible to implement in general?", "single", [("Belady's Optimal (MIN)", True), ("FIFO", False), ("LRU", False), ("Clock", False)], "Optimal replacement requires future knowledge of page references."),
            ("What hardware component caches recent virtual-to-physical address translations?", "single", [("TLB (Translation Lookaside Buffer)", True), ("ALU", False), ("DMA Controller", False), ("Northbridge", False)], "The TLB accelerates virtual memory address translation."),
            ("A binary semaphore can only take values 0 and 1.", "true_false", [("True", True), ("False", False)], "Binary semaphores function similarly to mutex locks with states 0 and 1."),
            ("Which state transition occurs when a running process requests disk I/O?", "single", [("Running to Waiting/Blocked", True), ("Ready to Terminated", False), ("Waiting to Running", False), ("New to Terminated", False)], "Processes block in the waiting state until I/O completes."),
            ("What is internal fragmentation?", "single", [("Wasted space inside an allocated fixed-size memory block", True), ("Free memory scattered between partitions", False), ("Corrupted swap sectors", False), ("Unlinked shared libraries", False)], "Fixed-size frames/blocks leave unused space inside the allocation."),
            ("Which system call creates a new child process in POSIX/Unix?", "single", [("fork()", True), ("exec()", False), ("wait()", False), ("exit()", False)], "fork() duplicates the calling process."),
        ],
    },
    "Computer Networks": {
        "chapters": [
            "OSI & TCP/IP Models",
            "Routing & Network Security",
        ],
        "questions": [
            ("At which OSI layer does IP (Internet Protocol) operate?", "single", [("Network Layer (Layer 3)", True), ("Data Link Layer (Layer 2)", False), ("Transport Layer (Layer 4)", False), ("Session Layer (Layer 5)", False)], "IP handles logical addressing and routing at Layer 3."),
            ("Which protocol provides reliable, ordered, connection-oriented delivery?", "single", [("TCP", True), ("UDP", False), ("ICMP", False), ("ARP", False)], "TCP uses sequence numbers, ACKs, and flow control."),
            ("UDP guarantees packet delivery and ordering.", "true_false", [("True", False), ("False", True)], "UDP is connectionless and best-effort without delivery guarantees."),
            ("Which protocols operate at the Application Layer?", "multiple", [("HTTP", True), ("DNS", True), ("TLS/HTTPS", True), ("ARP", False)], "HTTP, DNS, and HTTPS are application-layer protocols; ARP operates between L2/L3."),
            ("What is the default port number for HTTPS?", "single", [("443", True), ("80", False), ("22", False), ("53", False)], "HTTPS uses TCP port 443."),
            ("Which protocol resolves an IPv4 address to a MAC address on a local LAN?", "single", [("ARP", True), ("DNS", False), ("DHCP", False), ("BGP", False)], "Address Resolution Protocol maps IP addresses to link-layer MAC addresses."),
            ("What does CIDR notation /24 represent in IPv4?", "single", [("24 network bits (255.255.255.0)", True), ("24 host bits", False), ("24 subnets", False), ("24 routers", False)], "/24 indicates a 24-bit network prefix."),
            ("BGP is the primary inter-domain routing protocol of the Internet.", "true_false", [("True", True), ("False", False)], "Border Gateway Protocol exchanges routing info between Autonomous Systems."),
            ("Which attack floods a target with half-open TCP connections?", "single", [("SYN Flood", True), ("SQL Injection", False), ("ARP Spoofing", False), ("DNS Cache Poisoning", False)], "SYN floods exhaust server connection state tables."),
            ("What is the purpose of DNS?", "single", [("Translate human-readable domain names to IP addresses", True), ("Encrypt HTTP payloads", False), ("Assign MAC addresses", False), ("Compress TCP headers", False)], "DNS provides distributed hostname-to-IP resolution."),
        ],
    },
    "Artificial Intelligence": {
        "chapters": [
            "Search & Heuristics",
            "Knowledge Representation & Logic",
        ],
        "questions": [
            ("Which search algorithm uses f(n) = g(n) + h(n) to find optimal paths?", "single", [("A* Search", True), ("Breadth-First Search", False), ("Depth-First Search", False), ("Hill Climbing", False)], "A* combines path cost g(n) and admissible heuristic h(n)."),
            ("When is a heuristic h(n) considered admissible?", "single", [("It never overestimates the true cost to reach the goal", True), ("It always equals zero", False), ("It is strictly greater than g(n)", False), ("It runs in O(1) memory", False)], "Admissibility guarantees A* finds optimal solutions."),
            ("Breadth-First Search is complete on finite graphs.", "true_false", [("True", True), ("False", False)], "BFS explores level by level and finds a solution if one exists."),
            ("Which techniques are used in adversarial game playing?", "multiple", [("Minimax", True), ("Alpha-Beta Pruning", True), ("K-Means", False), ("Expectimax", True)], "Minimax, Alpha-Beta Pruning, and Expectimax model adversarial/stochastic games."),
            ("What does Alpha-Beta pruning achieve compared to standard Minimax?", "single", [("Produces the same optimal move while pruning irrelevant branches", True), ("Changes the game outcome", False), ("Eliminates the need for evaluation functions", False), ("Requires random sampling", False)], "Alpha-Beta pruning safely skips branches that cannot affect the final decision."),
            ("In propositional logic, what is Modus Ponens?", "single", [("From P and P -> Q, infer Q", True), ("From P -> Q, infer P", False), ("From not Q, infer P", False), ("From P or Q, infer P", False)], "Modus Ponens is the fundamental forward inference rule."),
            ("Hill climbing can get stuck in local optima.", "true_false", [("True", True), ("False", False)], "Greedy local search may plateau or halt at local maxima."),
            ("Which agent architecture maintains an internal state to track unobservable aspects of the world?", "single", [("Model-based reflex agent", True), ("Simple reflex agent", False), ("Stateless lookup table", False), ("Random agent", False)], "Model-based agents update internal state using transition models."),
            ("What is the Turing Test designed to evaluate?", "single", [("Whether a machine exhibits indistinguishable intelligent conversation", True), ("CPU clock speed", False), ("Memory bandwidth", False), ("Compiler correctness", False)], "Alan Turing proposed the imitation game in 1950."),
            ("Which search strategy uses O(bd) space where b is branching factor and d is depth?", "single", [("Breadth-First Search", True), ("Depth-First Search", False), ("Iterative Deepening DFS", False), ("Simulated Annealing", False)], "BFS stores all frontier nodes at depth d."),
        ],
    },
    "Machine Learning": {
        "chapters": [
            "Supervised Learning & Regression",
            "Neural Networks & Evaluation",
        ],
        "questions": [
            ("Which metric is most appropriate for evaluating an imbalanced binary classifier?", "single", [("F1-Score / PR-AUC", True), ("Raw Accuracy", False), ("Mean Squared Error", False), ("R-Squared", False)], "Accuracy can be misleading under severe class imbalance."),
            ("What causes overfitting in a machine learning model?", "single", [("Model learns noise in training data and generalizes poorly", True), ("Model has too few parameters", False), ("Training set is infinitely large", False), ("Learning rate is zero", False)], "Overfitting yields low training error but high validation error."),
            ("L1 regularization (Lasso) tends to produce sparse feature weights.", "true_false", [("True", True), ("False", False)], "L1 penalty drives less-important weights to exact zero."),
            ("Which algorithms are supervised learning methods?", "multiple", [("Linear Regression", True), ("Random Forest", True), ("Support Vector Machine", True), ("K-Means Clustering", False)], "K-Means is unsupervised; the others require labeled targets."),
            ("What is the purpose of the ReLU activation function?", "single", [("Introduce non-linearity via max(0, x)", True), ("Normalize probabilities to sum to 1", False), ("Compute L2 loss", False), ("Sort feature vectors", False)], "ReLU mitigates vanishing gradients for positive inputs."),
            ("Which algorithm updates weights using the gradient of the loss function?", "single", [("Gradient Descent", True), ("PCA", False), ("DBSCAN", False), ("Apriori", False)], "Gradient descent steps opposite the loss gradient."),
            ("K-Fold Cross-Validation helps estimate how well a model generalizes to unseen data.", "true_false", [("True", True), ("False", False)], "Cross-validation averages performance across k validation folds."),
            ("What does Softmax output in a multi-class neural network?", "single", [("A probability distribution summing to 1 across classes", True), ("Binary step values", False), ("Negative logits", False), ("Cluster centroids", False)], "Softmax exponentiates and normalizes logits into probabilities."),
            ("Which technique reduces dimensionality by projecting data onto orthogonal directions of maximum variance?", "single", [("PCA (Principal Component Analysis)", True), ("Decision Tree", False), ("Naive Bayes", False), ("Dropout", False)], "PCA finds orthogonal principal components."),
            ("What is a Confusion Matrix used for?", "single", [("Summarizing TP, FP, TN, and FN classification counts", True), ("Initializing neural weights", False), ("Shuffling batches", False), ("Selecting learning rates", False)], "Confusion matrices break down predictions vs ground truth."),
        ],
    },
    "Web Development": {
        "chapters": [
            "HTML/CSS & DOM",
            "REST APIs & Flask Backend",
        ],
        "questions": [
            ("Which HTTP method is idempotent and typically used to replace a resource?", "single", [("PUT", True), ("POST", False), ("CONNECT", False), ("TRACE", False)], "PUT replaces the target resource idempotently."),
            ("Which HTTP status code indicates a resource was successfully created?", "single", [("201 Created", True), ("200 OK", False), ("404 Not Found", False), ("403 Forbidden", False)], "201 signals successful resource creation."),
            ("CSRF tokens protect web forms against Cross-Site Request Forgery attacks.", "true_false", [("True", True), ("False", False)], "CSRF tokens verify that state-changing requests originate from the trusted site."),
            ("Which are valid CSS Flexbox properties?", "multiple", [("justify-content", True), ("align-items", True), ("flex-direction", True), ("table-layout", False)], "justify-content, align-items, and flex-direction control flex containers."),
            ("In Flask, which decorator binds a Python function to a URL path?", "single", [("@app.route()", True), ("@app.url()", False), ("@app.path()", False), ("@app.bind()", False)], "@app.route() registers URL rules on the Flask app or Blueprint."),
            ("What does JSON stand for?", "single", [("JavaScript Object Notation", True), ("Java Standard Object Network", False), ("Joined Schema Object Name", False), ("JavaScript Online Node", False)], "JSON is a lightweight text data interchange format."),
            ("HTTPOnly cookies cannot be read via client-side document.cookie JavaScript.", "true_false", [("True", True), ("False", False)], "HttpOnly mitigates session token theft via XSS."),
            ("Which HTML5 element represents the dominant main content of a document?", "single", [("<main>", True), ("<div>", False), ("<span>", False), ("<head>", False)], "<main> provides semantic landmark structure."),
            ("Which Flask object stores per-user session data across requests?", "single", [("session", True), ("g", False), ("current_app", False), ("blueprint", False)], "Flask's signed cookie session persists user state across requests."),
            ("What does CORS stand for in web browsers?", "single", [("Cross-Origin Resource Sharing", True), ("Core Object Request Service", False), ("Cached Origin Routing System", False), ("Client Output Rendering Standard", False)], "CORS controls cross-origin HTTP requests."),
        ],
    },
}

# 15 Quizzes mapped to subjects, chapters, and teacher indices
QUIZ_BLUEPRINTS = [
    ("Python Fundamentals & Control Flow", "Python Programming", "Variables & Control Flow", "easy", 20, 0),
    ("Python OOP & File Systems", "Python Programming", "OOP & File Handling", "medium", 25, 0),
    ("Java Core & Object-Oriented Design", "Java Programming", "Core Syntax & OOP", "medium", 30, 1),
    ("Java Concurrency & Collections", "Java Programming", "Exception Handling & Threads", "hard", 35, 1),
    ("Relational Databases & SQL Mastery", "Database Management Systems", "SQL & Joins", "medium", 30, 2),
    ("DB Normalization & ACID Transactions", "Database Management Systems", "Normalization & Transactions", "hard", 30, 2),
    ("OS Process Scheduling & Threads", "Operating Systems", "Process Scheduling", "medium", 25, 3),
    ("Virtual Memory & Deadlock Prevention", "Operating Systems", "Memory Management", "hard", 35, 3),
    ("OSI Layers & TCP/IP Networking", "Computer Networks", "OSI & TCP/IP Models", "easy", 20, 4),
    ("Routing Protocols & Network Security", "Computer Networks", "Routing & Network Security", "medium", 30, 4),
    ("Heuristic Search & Game Playing", "Artificial Intelligence", "Search & Heuristics", "medium", 25, 0),
    ("Logic & Knowledge Representation", "Artificial Intelligence", "Knowledge Representation & Logic", "hard", 30, 2),
    ("Supervised Learning & Model Evaluation", "Machine Learning", "Supervised Learning & Regression", "medium", 30, 3),
    ("Neural Networks & Deep Learning Basics", "Machine Learning", "Neural Networks & Evaluation", "hard", 35, 4),
    ("Modern Web & REST APIs with Flask", "Web Development", "REST APIs & Flask Backend", "medium", 25, 1),
]


def _get_or_create_role(name, desc):
    role = Role.query.filter_by(name=name).first()
    if not role:
        role = Role(name=name, description=desc)
        db.session.add(role)
        db.session.flush()
    return role


def seed_demo_data():
    """Idempotently populate realistic demo teachers, students, curriculum, quizzes, and attempts."""
    rng = random.Random(2026)
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    student_role = _get_or_create_role('student', 'Student taking examinations and viewing scorecards')
    teacher_role = _get_or_create_role('teacher', 'Instructor authoring quizzes and reviewing cohort analytics')
    admin_role = _get_or_create_role('admin', 'Platform administrator managing users and system integrity')

    stats = {
        'admins_created': 0,
        'teachers_created': 0,
        'students_created': 0,
        'question_banks_created': 0,
        'quizzes_created': 0,
        'questions_created': 0,
        'attempts_created': 0,
    }

    # 0. Seed 1 Demo Admin (preserving any existing real admin)
    demo_admin = User.query.filter_by(username='demo_admin').first()
    if not demo_admin:
        demo_admin = User(
            username='demo_admin',
            email='admin@demo.quizmaster.edu',
            full_name='Demo Platform Administrator',
            role_id=admin_role.id,
            is_active=True,
            created_at=now - timedelta(days=90)
        )
        demo_admin.set_password(DEMO_ADMIN_PASSWORD)
        db.session.add(demo_admin)
        db.session.flush()
        stats['admins_created'] += 1

    # 1. Seed 5 Demo Teachers
    teacher_objs = []
    for username, email, full_name in DEMO_TEACHERS:
        user = User.query.filter_by(username=username).first()
        if not user:
            user = User(
                username=username,
                email=email,
                full_name=full_name,
                role_id=teacher_role.id,
                is_active=True,
                created_at=now - timedelta(days=rng.randint(45, 90))
            )
            user.set_password(DEMO_TEACHER_PASSWORD)
            db.session.add(user)
            db.session.flush()
            stats['teachers_created'] += 1
        teacher_objs.append(user)

    # 2. Seed 30 Demo Students
    student_objs = []
    for idx, full_name in enumerate(DEMO_STUDENT_NAMES, start=1):
        username = f"demo_student_{idx:02d}"
        email = f"student{idx:02d}@demo.quizmaster.edu"
        user = User.query.filter_by(username=username).first()
        if not user:
            user = User(
                username=username,
                email=email,
                full_name=full_name,
                role_id=student_role.id,
                is_active=True,
                created_at=now - timedelta(days=rng.randint(5, 65))
            )
            user.set_password(DEMO_STUDENT_PASSWORD)
            db.session.add(user)
            db.session.flush()
            stats['students_created'] += 1
        student_objs.append(user)

    # 3. Seed Question Banks per (Teacher, Subject) and link quiz questions
    def _get_or_create_bank(teacher_user, subj):
        bank_name = f"{subj} Question Bank"
        qb = QuestionBank.query.filter_by(teacher_id=teacher_user.id, subject=subj).first()
        if not qb:
            chapters = CURRICULUM.get(subj, {}).get('chapters', [])
            qb = QuestionBank(
                name=bank_name,
                subject=subj,
                description=f"Reusable {subj} question repository ({', '.join(chapters)}) [DEMO DATA]",
                teacher_id=teacher_user.id
            )
            db.session.add(qb)
            db.session.flush()
            stats['question_banks_created'] += 1
        return qb

    # 4. Seed 15 Quizzes & 150+ Questions (linked directly to teacher's Question Bank)
    quiz_objs = []
    for q_idx, (title, subject, chapter, difficulty, duration, t_idx) in enumerate(QUIZ_BLUEPRINTS):
        creator = teacher_objs[t_idx]
        qb = _get_or_create_bank(creator, subject)
        quiz = Quiz.query.filter_by(title=title, creator_id=creator.id).first()
        if not quiz:
            # 13 open published, 1 upcoming-published, 1 draft
            is_pub = (q_idx < 14)
            start_t = (now + timedelta(days=3)) if q_idx == 13 else None
            end_t = (now + timedelta(days=10)) if q_idx == 13 else None

            quiz = Quiz(
                title=title,
                subject=subject,
                chapter=chapter,
                description=f"[DEMO DATA] Comprehensive assessment on {chapter} ({subject}).",
                difficulty=difficulty,
                creator_id=creator.id,
                duration_minutes=duration,
                pass_marks=5.0,
                is_published=is_pub,
                allow_explanations=True,
                allow_result_view=True,
                negative_marking=(difficulty == 'hard'),
                negative_mark_rate=0.25 if difficulty == 'hard' else 0.0,
                start_time=start_t,
                end_time=end_t,
                created_at=now - timedelta(days=rng.randint(10, 40))
            )
            db.session.add(quiz)
            db.session.flush()
            stats['quizzes_created'] += 1

            # Add 10-11 questions per quiz (>= 150 total across 15 quizzes)
            q_pool = CURRICULUM[subject]['questions']
            for order_i, (prompt, q_type, opts, expl) in enumerate(q_pool, start=1):
                question = Question(
                    quiz_id=quiz.id,
                    bank_id=qb.id,
                    subject=subject,
                    chapter=chapter,
                    prompt=prompt,
                    question_type=q_type,
                    marks=1.0,
                    difficulty=difficulty,
                    explanation=expl,
                    order_num=order_i
                )
                db.session.add(question)
                db.session.flush()
                stats['questions_created'] += 1

                for opt_i, (opt_text, is_corr) in enumerate(opts, start=1):
                    db.session.add(QuestionOption(
                        question_id=question.id,
                        option_text=opt_text,
                        is_correct=is_corr,
                        order_num=opt_i
                    ))

            quiz.calculate_total_marks()
            quiz.pass_marks = round(quiz.total_marks * 0.5, 1)
            db.session.flush()
        else:
            # Ensure existing demo quiz questions are linked to the teacher's Question Bank
            for existing_q in quiz.questions:
                if existing_q.bank_id is None:
                    existing_q.bank_id = qb.id

        quiz_objs.append(quiz)

    # 5. Seed 120+ Realistic Quiz Attempts & Results across published open quizzes
    open_quizzes = [q for q in quiz_objs if q.is_published and (q.start_time is None or q.start_time <= now)]
    for student in student_objs:
        # Skip if student already has seeded attempts (ensures strict idempotency)
        existing_cnt = QuizAttempt.query.filter_by(student_id=student.id).count()
        if existing_cnt >= 4:
            continue
        # Each student attempts 4 to 5 quizzes -> 30 * 4.5 = ~135 attempts
        chosen_quizzes = rng.sample(open_quizzes, min(len(open_quizzes), rng.randint(4, 5)))
        for quiz in chosen_quizzes:
            existing_attempt = QuizAttempt.query.filter_by(quiz_id=quiz.id, student_id=student.id).first()
            if existing_attempt:
                continue

            days_ago = rng.randint(1, 28)
            start_dt = now - timedelta(days=days_ago, hours=rng.randint(1, 12))
            time_taken_sec = rng.randint(max(120, quiz.duration_minutes * 20), quiz.duration_minutes * 55)
            end_dt = start_dt + timedelta(seconds=time_taken_sec)

            attempt = QuizAttempt(
                quiz_id=quiz.id,
                student_id=student.id,
                start_time=start_dt,
                end_time=end_dt,
                allocated_duration_seconds=quiz.duration_minutes * 60,
                is_completed=True,
                status='completed'
            )
            db.session.add(attempt)
            db.session.flush()
            stats['attempts_created'] += 1

            # Student skill factor gives varied realistic scores (40% to 100%)
            skill = rng.uniform(0.45, 0.95)
            questions = Question.query.filter_by(quiz_id=quiz.id).order_by(Question.order_num).all()
            correct_cnt = 0
            incorrect_cnt = 0
            unanswered_cnt = 0
            score = 0.0
            max_score = 0.0

            for q in questions:
                max_score += q.marks
                opts = QuestionOption.query.filter_by(question_id=q.id).all()
                corr_ids = [o.id for o in opts if o.is_correct]
                wrong_ids = [o.id for o in opts if not o.is_correct]

                roll = rng.random()
                if roll < 0.04:
                    # Unanswered
                    selected = []
                    is_corr = False
                    q_marks = 0.0
                    unanswered_cnt += 1
                elif roll < skill:
                    selected = corr_ids
                    is_corr = True
                    q_marks = q.marks
                    score += q.marks
                    correct_cnt += 1
                else:
                    selected = [rng.choice(wrong_ids)] if wrong_ids else corr_ids
                    is_corr = False
                    deduct = (q.marks * quiz.negative_mark_rate) if quiz.negative_marking else 0.0
                    q_marks = -deduct
                    score -= deduct
                    incorrect_cnt += 1

                ans = StudentAnswer(
                    attempt_id=attempt.id,
                    question_id=q.id,
                    is_marked_for_review=(rng.random() < 0.1),
                    is_correct=is_corr,
                    marks_obtained=q_marks,
                    answered_at=end_dt - timedelta(seconds=rng.randint(10, 60))
                )
                ans.set_selected_option_ids(selected)
                db.session.add(ans)

            score = max(0.0, round(score, 2))
            max_score = max(1.0, round(max_score, 2))
            pct = round((score / max_score) * 100.0, 2)
            db.session.add(QuizResult(
                attempt_id=attempt.id,
                quiz_id=quiz.id,
                student_id=student.id,
                total_questions=len(questions),
                answered_questions=len(questions) - unanswered_cnt,
                correct_answers=correct_cnt,
                incorrect_answers=incorrect_cnt,
                unanswered_questions=unanswered_cnt,
                score_obtained=score,
                maximum_score=max_score,
                percentage=pct,
                is_passed=(score >= quiz.pass_marks),
                completed_at=end_dt
            ))

    # 6. Seed representative AuditLog & Notification entries for demo activity
    if stats['attempts_created'] > 0:
        for t in teacher_objs:
            db.session.add(AuditLog(
                user_id=t.id,
                action='demo_quiz_published',
                resource_type='quiz',
                details=f'[DEMO DATA] {t.full_name} published demo curriculum quizzes.',
                ip_address='127.0.0.1',
                created_at=now - timedelta(days=rng.randint(2, 15))
            ))
            db.session.add(Notification(
                user_id=t.id,
                title='New Student Submissions',
                message='[DEMO DATA] Students have completed your published curriculum quizzes.',
                notification_type='info',
                created_at=now - timedelta(days=1)
            ))
        for st in student_objs[:10]:
            db.session.add(Notification(
                user_id=st.id,
                title='New Assessments Available',
                message='[DEMO DATA] New published quizzes are open for you to attempt.',
                notification_type='exam',
                created_at=now - timedelta(days=2)
            ))

    db.session.commit()
    return stats


def reset_demo_data():
    """Safely remove ONLY demo users and their associated quizzes/attempts/logs, preserving real users."""
    demo_users = User.query.filter(
        User.username.like('demo_%') | User.email.like('%@demo.quizmaster.edu')
    ).all()
    demo_user_ids = [u.id for u in demo_users]

    removed_counts = {
        'users_removed': len(demo_users),
        'quizzes_removed': 0,
    }

    if demo_user_ids:
        demo_quizzes = Quiz.query.filter(Quiz.creator_id.in_(demo_user_ids)).all()
        removed_counts['quizzes_removed'] = len(demo_quizzes)

        # Delete audit logs for demo users
        AuditLog.query.filter(AuditLog.user_id.in_(demo_user_ids)).delete(synchronize_session=False)

        # Deleting demo users cascades to their quizzes, attempts, question banks, etc.
        for u in demo_users:
            db.session.delete(u)

        db.session.commit()

    return removed_counts
