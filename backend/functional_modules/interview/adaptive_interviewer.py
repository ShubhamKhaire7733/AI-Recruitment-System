"""
Adaptive Interview Engine — powered by Google Gemini.

Generates interview questions dynamically based on the candidate's
previous answers, resume skills, experience level, and job description.
Uses Gemini 1.5 Flash for AI-powered question generation and evaluation,
with intelligent skill-based template fallback.
"""

import os
import json
import re
import random
import hashlib
import logging

from .llm_client import call_llm, call_llm_json

logger = logging.getLogger(__name__)

# Topics that must be covered in a complete interview
INTERVIEW_TOPICS = [
    "technical_skills",
    "problem_solving",
    "system_design",
    "behavioral",
    "situational",
    "communication",
    "cs_fundamentals",   # NEW: OS, DBMS, CN, DSA
]

MIN_QUESTIONS = 6   # minimum questions before considering ending
MAX_QUESTIONS = 15  # hard cap to prevent infinite interviews
MAX_SAME_TOPIC = 2  # never ask more than 2 consecutive questions on same topic
CONFIDENCE_THRESHOLD = 0.70  # end interview when overall confidence reaches this
MIN_TOPICS_BEFORE_END = 4   # must cover at least this many topics before ending

DIFFICULTY_LEVELS = ["easy", "medium", "hard"]


# ═══════════════════════════════════
#  EXPERIENCE LEVEL DETECTION
# ═══════════════════════════════════


def detect_experience_level(resume_text):
    """
    Detect candidate experience level from resume text.
    Returns: 'fresher', 'junior', 'mid', or 'senior'
    """
    if not resume_text:
        return "junior"

    text = resume_text.lower()

    # Look for explicit year mentions
    year_patterns = [
        (r'(\d+)\+?\s*years?\s*(of)?\s*(experience|exp)', None),
        (r'experience\s*[:=]?\s*(\d+)\+?\s*years?', None),
        (r'(\d+)\+?\s*yrs?\s*(of)?\s*(exp|experience)', None),
    ]

    max_years = 0
    for pattern, _ in year_patterns:
        matches = re.findall(pattern, text)
        for match in matches:
            try:
                years = int(match[0]) if isinstance(match, tuple) else int(match)
                max_years = max(max_years, years)
            except (ValueError, IndexError):
                continue

    # Count date ranges in work experience (e.g., "2020 - 2023")
    date_ranges = re.findall(r'(20\d{2})\s*[-–]\s*(20\d{2}|present|current)', text)
    if date_ranges:
        import datetime
        current_year = datetime.datetime.now().year
        for start, end in date_ranges:
            try:
                start_yr = int(start)
                end_yr = current_year if end in ('present', 'current') else int(end)
                years = end_yr - start_yr
                max_years = max(max_years, years)
            except ValueError:
                continue

    # Keyword-based detection
    fresher_keywords = ['intern', 'internship', 'fresher', 'fresh graduate',
                        'entry level', 'trainee', 'apprentice', 'student']
    senior_keywords = ['lead', 'architect', 'principal', 'staff engineer',
                       'director', 'vp of engineering', 'head of',
                       'senior architect', 'tech lead', 'cto']

    has_fresher = any(kw in text for kw in fresher_keywords)
    has_senior = any(kw in text for kw in senior_keywords)

    # Decide level
    if max_years >= 6 or has_senior:
        level = "senior"
    elif max_years >= 3:
        level = "mid"
    elif max_years >= 1 and not has_fresher:
        level = "junior"
    elif has_fresher or max_years == 0:
        level = "fresher"
    else:
        level = "junior"

    logger.info("Detected experience level: %s (years detected: %d, fresher_kw: %s, senior_kw: %s)",
                level, max_years, has_fresher, has_senior)
    return level


# ═══════════════════════════════════
#  AI ANSWER EVALUATION
# ═══════════════════════════════════


def evaluate_answer_with_ai(question, answer, topic=""):
    """
    Evaluate a candidate's answer using Gemini AI.
    Returns a dict: {score: 0-10, confidence: 0.0-1.0, quality: str,
                     feedback: str, strengths: [], weaknesses: []}
    Falls back to heuristic scoring if Gemini is unavailable.
    """
    if not answer or not answer.strip():
        return {
            "score": 0, "confidence": 0.0, "quality": "poor",
            "feedback": "No answer provided.", "strengths": [], "weaknesses": ["Did not answer"],
            "source": "heuristic"
        }

    prompt = f"""You are an expert technical interviewer evaluating a candidate's answer.
Be objective and concise. Return ONLY a valid JSON object.

Topic: {topic}
Question: {question}
Answer: {answer}

Score from 0 to 10 based on:
- Correctness and technical accuracy
- Depth and detail
- Clarity and structure
- Real examples or metrics used
- Reasoning quality

Return ONLY this JSON (no markdown):
{{
  "score": <integer 0-10>,
  "confidence": <float 0.0-1.0>,
  "quality": "poor|medium|good",
  "feedback": "<1 sentence summary>",
  "strengths": ["<strength1>", "<strength2>"],
  "weaknesses": ["<weakness1>"]
}}"""

    data = call_llm_json(prompt)
    if data:
        try:
            score = max(0, min(10, int(data.get("score", 0))))
            confidence = max(0.0, min(1.0, float(data.get("confidence", score / 10))))
            quality = data.get("quality", "poor" if score < 4 else "medium" if score < 7 else "good")
            logger.info("AI evaluation: score=%d quality=%s topic=%s", score, quality, topic)
            return {
                "score": score,
                "confidence": confidence,
                "quality": quality,
                "feedback": data.get("feedback", ""),
                "strengths": data.get("strengths", []),
                "weaknesses": data.get("weaknesses", []),
                "source": "gemini"
            }
        except (ValueError, KeyError) as e:
            logger.warning("Failed to parse AI evaluation response: %s", e)

    # ── Heuristic fallback ──
    quality, heuristic_score = _assess_answer_quality(answer)
    score = int(heuristic_score * 10)
    return {
        "score": score,
        "confidence": heuristic_score,
        "quality": quality,
        "feedback": f"Heuristic evaluation based on answer length and structure (score: {score}/10).",
        "strengths": ["Responded to the question"] if score >= 4 else [],
        "weaknesses": ["More detail and examples needed"] if score < 7 else [],
        "source": "heuristic"
    }


def _get_next_difficulty(last_score):
    """
    Determine next question difficulty based on last answer score (0-10).
    Strong answer  (>=8) -> escalate to hard
    Average answer (4-7) -> stay medium
    Weak answer    (<4)  -> drop to easy
    """
    if last_score >= 8:
        return "hard"
    elif last_score >= 4:
        return "medium"
    else:
        return "easy"


# ═══════════════════════════════════
#  RESUME & SKILL ANALYSIS
# ═══════════════════════════════════


def _clean_skills(skills):
    """Extract short, clean skill names from raw JD skill strings."""
    if not skills:
        return []
    cleaned = []
    for s in skills:
        s = re.sub(r'^[•\-\*]\s*', '', s.strip())
        paren = re.findall(r'\(e\.g\.?,?\s*([^)]+)\)', s)
        if paren:
            for p in paren:
                for item in p.split(','):
                    item = item.strip().strip('.')
                    if item and len(item) < 30:
                        cleaned.append(item)
        elif len(s) < 40:
            cleaned.append(s)
    return cleaned[:8] if cleaned else ["relevant technologies"]


def _extract_skills_from_text(text):
    """Extract likely skill/technology names from resume or JD text."""
    if not text:
        return []

    tech_patterns = [
        r'\b(Python|Java|JavaScript|TypeScript|C\+\+|C#|Ruby|Go|Rust|PHP|Swift|Kotlin|Scala|R|MATLAB|Dart|Perl|Lua|Elixir|Haskell)\b',
        r'\b(React|Angular|Vue|Next\.?js|Express|Django|Flask|Spring\s*Boot|FastAPI|Node\.?js|Rails|Svelte|Nuxt|Remix|Gatsby|Laravel|ASP\.NET)\b',
        r'\b(MySQL|PostgreSQL|MongoDB|Redis|Cassandra|DynamoDB|Oracle|SQL\s*Server|SQLite|Firebase|Neo4j|Elasticsearch|CouchDB|MariaDB|Supabase)\b',
        r'\b(AWS|Azure|GCP|Docker|Kubernetes|Jenkins|CI/CD|Terraform|Ansible|GitHub\s*Actions|Heroku|Vercel|Netlify|CloudFlare|Nginx|Apache)\b',
        r'\b(Machine\s*Learning|Deep\s*Learning|NLP|TensorFlow|PyTorch|Pandas|NumPy|Scikit-learn|OpenCV|Keras|XGBoost|BERT|LLM|GPT|Transformers|Hugging\s*Face|YOLO|Computer\s*Vision)\b',
        r'\b(REST\s*API|GraphQL|Microservices|Git|Linux|Agile|Scrum|DevOps|CI/CD|Testing|JWT|OAuth|WebSocket|RabbitMQ|Kafka|gRPC|Celery)\b',
        r'\b(Data\s*Structures|Algorithms|System\s*Design|OOP|Design\s*Patterns|SOLID|Clean\s*Code|TDD|BDD|CQRS|Event\s*Sourcing)\b',
        r'\b(React\s*Native|Flutter|SwiftUI|Jetpack\s*Compose|Xamarin|Ionic|Android|iOS)\b',
    ]

    skills = set()
    for pattern in tech_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        skills.update(m.strip() for m in matches)

    logger.info("Extracted skills: %s", list(skills)[:15])
    return list(skills)


def _extract_cs_topics_from_resume(resume_text):
    """Detect which CS fundamental topics the candidate has listed or studied."""
    if not resume_text:
        return []

    text = resume_text.lower()
    cs_map = {
        "os": ["operating system", "os ", "process", "thread", "scheduling",
               "deadlock", "memory management", "paging", "virtual memory",
               "context switch", "semaphore", "mutex"],
        "dbms": ["dbms", "database management", "sql", "normalization", "acid",
                 "transaction", "relational database", "er diagram", "indexing",
                 "query optimization", "stored procedure"],
        "cn": ["computer network", "networking", "tcp", "udp", "http", "https",
               "osi model", "ip address", "dns", "routing", "firewall",
               "socket programming", "network protocol"],
        "dsa": ["data structure", "algorithm", "sorting", "searching", "linked list",
                "binary tree", "graph", "hash", "stack", "queue", "heap",
                "dynamic programming", "greedy", "recursion", "time complexity",
                "space complexity", "big o"],
    }

    detected = []
    for topic, keywords in cs_map.items():
        if any(kw in text for kw in keywords):
            detected.append(topic)

    logger.info("Detected CS topics from resume: %s", detected)
    return detected


def _extract_projects_from_resume(resume_text):
    """Extract project names, descriptions, and achievements from resume text."""
    if not resume_text:
        return []

    projects = []
    lines = resume_text.split('\n')
    for i, line in enumerate(lines):
        line = line.strip()
        if re.search(r'(project|built|developed|created|designed|implemented|architected|deployed|launched|automated)', line, re.IGNORECASE):
            cleaned = re.sub(r'^[•\-\*\d\.]+\s*', '', line).strip()
            if 10 < len(cleaned) < 150:
                projects.append(cleaned)

    logger.info("Extracted projects: %s", [p[:50] for p in projects[:5]])
    return projects[:8]


def _extract_companies_and_roles(resume_text):
    """Extract company names and roles from resume text."""
    if not resume_text:
        return []

    roles = []
    lines = resume_text.split('\n')
    role_keywords = r'(engineer|developer|intern|analyst|architect|lead|manager|consultant|scientist|designer|associate|specialist)'

    for line in lines:
        line = line.strip()
        if re.search(role_keywords, line, re.IGNORECASE) and 10 < len(line) < 120:
            cleaned = re.sub(r'^[•\-\*\d\.]+\s*', '', line).strip()
            if cleaned:
                roles.append(cleaned)

    return roles[:5]


def _extract_achievements(resume_text):
    """Extract achievement/impact statements from resume."""
    if not resume_text:
        return []

    achievements = []
    lines = resume_text.split('\n')
    achievement_patterns = r'(reduced|improved|increased|optimized|automated|saved|achieved|delivered|scaled|migrated|integrated|led|managed|mentored|\d+%|\d+x)'

    for line in lines:
        line = line.strip()
        if re.search(achievement_patterns, line, re.IGNORECASE) and 15 < len(line) < 200:
            cleaned = re.sub(r'^[•\-\*\d\.]+\s*', '', line).strip()
            if cleaned:
                achievements.append(cleaned)

    return achievements[:6]


# ═══════════════════════════════════
#  ANSWER QUALITY ANALYSIS
# ═══════════════════════════════════


def _assess_answer_quality(answer):
    """
    Heuristic to assess candidate answer quality.
    Returns: ('poor', score), ('medium', score), or ('good', score)
    Score is a float 0.0 - 1.0
    """
    if not answer or not answer.strip():
        return "poor", 0.0

    word_count = len(answer.split())
    text = answer.lower()

    if word_count < 10:
        base = 0.15
        quality = "poor"
    elif word_count < 25:
        base = 0.35
        quality = "poor"
    elif word_count < 50:
        base = 0.55
        quality = "medium"
    elif word_count < 100:
        base = 0.75
        quality = "good"
    else:
        base = 0.85
        quality = "good"

    specificity_bonus = 0.0
    if re.search(r'\d+', text):
        specificity_bonus += 0.05
    if re.search(r'(for example|for instance|such as|specifically|in particular)', text):
        specificity_bonus += 0.05
    if re.search(r'(because|since|due to|resulted in|which led to)', text):
        specificity_bonus += 0.05

    score = min(1.0, base + specificity_bonus)
    return quality, score


def _compute_topic_confidence(conversation_history):
    """
    Compute per-topic confidence scores.
    Uses AI-evaluated `answer_score` field when available,
    otherwise falls back to the word-count heuristic.
    Returns: dict of {topic: confidence_score (0.0-1.0)}
    """
    topic_scores = {}

    for entry in conversation_history:
        topic = entry.get("topic", "unknown")

        if "answer_score" in entry:
            score = max(0.0, min(1.0, float(entry["answer_score"]) / 10.0))
        else:
            answer = entry.get("answer", "")
            _, score = _assess_answer_quality(answer)

        if topic not in topic_scores:
            topic_scores[topic] = []
        topic_scores[topic].append(score)

    topic_confidence = {}
    for topic, scores in topic_scores.items():
        if not scores:
            topic_confidence[topic] = 0.0
            continue
        weights = [1 + i * 0.5 for i in range(len(scores))]
        weighted_sum = sum(s * w for s, w in zip(scores, weights))
        topic_confidence[topic] = min(1.0, weighted_sum / sum(weights))

    return topic_confidence


def _should_end_interview(conversation_history, topics_covered, question_number):
    """
    Decide if the interview should end based on confidence assessment.
    Returns: (should_end: bool, reason: str)
    """
    # Hard cap
    if question_number > MAX_QUESTIONS:
        return True, f"reached maximum {MAX_QUESTIONS} questions"

    # Must ask at least MIN_QUESTIONS
    if question_number <= MIN_QUESTIONS:
        return False, f"minimum {MIN_QUESTIONS} questions not reached yet"

    # Need at least MIN_TOPICS_BEFORE_END topics covered
    if len(topics_covered) < MIN_TOPICS_BEFORE_END:
        return False, f"only {len(topics_covered)}/{MIN_TOPICS_BEFORE_END} minimum topics covered"

    # Compute per-topic confidence
    topic_confidence = _compute_topic_confidence(conversation_history)

    if topic_confidence:
        overall_confidence = sum(topic_confidence.values()) / len(topic_confidence)
    else:
        return False, "no confidence data yet"

    # Check for weak topics that need more probing
    weak_topics = [
        t for t, c in topic_confidence.items()
        if c < 0.35 and t in INTERVIEW_TOPICS
    ]

    if weak_topics and question_number < MAX_QUESTIONS - 2:
        return False, f"weak topic(s) need probing: {', '.join(weak_topics)}"

    # Streak of good answers = candidate is clearly strong
    if len(conversation_history) >= 3:
        recent = conversation_history[-3:]
        recent_qualities = [_assess_answer_quality(e.get("answer", ""))[0] for e in recent]
        if all(q == "good" for q in recent_qualities) and overall_confidence >= 0.65:
            return True, f"strong performance - 3 consecutive good answers (confidence: {overall_confidence:.0%})"

    # Standard confidence threshold
    if overall_confidence >= CONFIDENCE_THRESHOLD:
        return True, f"confidence threshold met: {overall_confidence:.0%}"

    # All topics covered with decent scores
    required_covered = sum(1 for t in INTERVIEW_TOPICS if t in topic_confidence and topic_confidence[t] >= 0.45)
    if required_covered >= 5 and overall_confidence >= 0.55:
        return True, f"5+ topics assessed with adequate confidence: {overall_confidence:.0%}"

    return False, f"continuing interview (confidence: {overall_confidence:.0%}, topics: {len(topics_covered)})"


def _should_follow_up(conversation_history):
    """
    Decide if the next question should be a follow-up.
    Enhanced: explicitly checks for short answers (< 15 words).
    Returns: (should_follow_up: bool, reason: str, last_score: int)
    """
    if not conversation_history:
        return False, "no history", 5

    last_entry = conversation_history[-1]
    last_answer = last_entry.get("answer", "")
    word_count = len(last_answer.split()) if last_answer else 0

    # CHANGE 7: Short answer detection (< 15 words)
    if 0 < word_count < 15:
        logger.info("Short answer detected (%d words) - will ask follow-up", word_count)
        return True, "very short answer - needs elaboration", 2

    # Prefer AI score if stored
    if "answer_score" in last_entry:
        score_10 = int(last_entry["answer_score"])
        if score_10 <= 3:
            quality = "poor"
        elif score_10 <= 6:
            quality = "medium"
        else:
            quality = "good"
    else:
        quality, score_01 = _assess_answer_quality(last_answer)
        score_10 = int(score_01 * 10)

    if quality == "poor":
        return True, "poor answer - probe deeper", score_10
    elif quality == "medium":
        return random.random() < 0.4, "medium answer", score_10
    else:
        return False, "good answer - move to new topic", score_10


# ═══════════════════════════════════
#  CS FUNDAMENTALS QUESTION BANK
# ═══════════════════════════════════


def _get_cs_fundamentals_questions(cs_topics, experience_level):
    """
    Build CS fundamentals questions based on detected topics and experience level.
    """
    questions = []

    os_questions = {
        "fresher": [
            "What is the difference between a process and a thread?",
            "What is a context switch? Why is it expensive?",
            "Explain the difference between paging and segmentation.",
            "What is a deadlock? What are the four necessary conditions for a deadlock?",
            "What is virtual memory and why do we need it?",
        ],
        "junior": [
            "Explain the producer-consumer problem and how you would solve it using semaphores.",
            "What are the differences between user-level threads and kernel-level threads?",
            "Explain the different process scheduling algorithms and their trade-offs.",
            "What is thrashing and how does an operating system handle it?",
        ],
        "mid": [
            "How does the Linux kernel handle memory management for a high-throughput application?",
            "Explain how copy-on-write works and where it is used in modern operating systems.",
            "What is the difference between a spin lock and a mutex? When would you use each?",
        ],
        "senior": [
            "How would you design a custom memory allocator optimized for a specific workload pattern?",
            "Explain the trade-offs between different I/O models (blocking, non-blocking, async, multiplexing) at the OS level.",
            "How does NUMA architecture affect application performance and how would you optimize for it?",
        ],
    }

    dbms_questions = {
        "fresher": [
            "What are the ACID properties in a database? Explain each one.",
            "What is normalization? Explain the first three normal forms.",
            "What is the difference between a primary key and a foreign key?",
            "Explain the difference between INNER JOIN and LEFT JOIN with an example.",
            "What is an index in a database? How does it improve query performance?",
        ],
        "junior": [
            "How would you optimize a slow database query? Walk me through your approach.",
            "What is the difference between a clustered and non-clustered index?",
            "Explain transaction isolation levels and when you would use each.",
            "What is database sharding and when would you consider it?",
        ],
        "mid": [
            "How would you design the database schema for a multi-tenant SaaS application?",
            "Explain the CAP theorem and how it affects your choice of database in a distributed system.",
            "When would you choose a NoSQL database over a relational database? Give specific examples.",
        ],
        "senior": [
            "How would you handle database migrations in a zero-downtime deployment environment?",
            "Explain write-ahead logging and its role in crash recovery. How would you tune it for performance?",
            "Design a data replication strategy for a globally distributed application with strong consistency requirements.",
        ],
    }

    cn_questions = {
        "fresher": [
            "What is the difference between TCP and UDP? When would you use each?",
            "Explain the OSI model and its seven layers briefly.",
            "What happens when you type a URL in the browser and press Enter?",
            "What is DNS and how does it resolve a domain name to an IP address?",
            "What is the difference between HTTP and HTTPS?",
        ],
        "junior": [
            "Explain how a TCP three-way handshake works.",
            "What is the difference between a hub, switch, and router?",
            "How does NAT work and why is it used?",
            "What are the common HTTP status codes and what do they mean?",
        ],
        "mid": [
            "How does a CDN work and how would you decide where to place CDN nodes?",
            "Explain how WebSockets differ from HTTP long polling. When would you use each?",
            "How would you debug a network latency issue between two microservices?",
        ],
        "senior": [
            "How would you design a custom application-layer protocol for a real-time trading system?",
            "Explain the trade-offs between gRPC and REST for inter-service communication at scale.",
            "How does BGP routing work and what are the security implications?",
        ],
    }

    dsa_questions = {
        "fresher": [
            "Explain the time complexity of binary search and when you would use it.",
            "What is the difference between an array and a linked list? When would you use each?",
            "How does a hash table work internally? What happens during a collision?",
            "Explain the difference between a stack and a queue. Give a real-world example of each.",
            "What is the time complexity of inserting into a heap?",
        ],
        "junior": [
            "Explain how you would detect a cycle in a linked list. What algorithm would you use?",
            "What is dynamic programming? Walk me through solving a simple DP problem.",
            "Explain the difference between BFS and DFS. When would you use each?",
            "How would you implement an LRU cache? What data structures would you use?",
        ],
        "mid": [
            "Explain the time complexity trade-offs between different sorting algorithms. When would you use merge sort vs quicksort?",
            "How would you design a data structure that supports insert, delete, and getRandom in O(1)?",
            "Explain how a balanced BST (like AVL or Red-Black tree) maintains balance during insertions.",
        ],
        "senior": [
            "How would you design a distributed rate limiter using appropriate data structures?",
            "Explain the trade-offs between different graph algorithms for finding shortest paths in a weighted graph with billions of nodes.",
            "Design an efficient data structure for autocomplete/typeahead search with prefix matching.",
        ],
    }

    topic_bank = {"os": os_questions, "dbms": dbms_questions, "cn": cn_questions, "dsa": dsa_questions}

    for topic in cs_topics:
        bank = topic_bank.get(topic, {})
        level_questions = bank.get(experience_level, bank.get("junior", []))
        questions.extend(level_questions)

    # If no specific CS topics detected, add a few basic ones
    if not cs_topics:
        questions.extend([
            "What are the ACID properties in a database?",
            "What is the difference between TCP and UDP?",
            "Explain how a hash table works internally.",
            "What is the difference between a process and a thread?",
        ])

    return questions


# ═══════════════════════════════════
#  QUESTION POOL BUILDER
# ═══════════════════════════════════


def _build_skill_questions(jd_skills, resume_skills, resume_text, topics_covered,
                           conversation_history, experience_level="junior"):
    """
    Build personalized questions based on JD skills, resume skills, projects,
    experience level, and previous answers.
    """
    all_jd = set(s.lower() for s in jd_skills)
    all_resume = set(s.lower() for s in resume_skills)

    skill_gaps = [s for s in jd_skills if s.lower() not in all_resume]
    common_skills = [s for s in jd_skills if s.lower() in all_resume]
    unique_resume = [s for s in resume_skills if s.lower() not in all_jd]

    projects = _extract_projects_from_resume(resume_text)
    roles = _extract_companies_and_roles(resume_text)
    achievements = _extract_achievements(resume_text)
    cs_topics = _extract_cs_topics_from_resume(resume_text)

    asked_about = set()
    if conversation_history:
        for entry in conversation_history:
            q = entry.get("question", "").lower()
            for skill in jd_skills + resume_skills:
                if skill.lower() in q:
                    asked_about.add(skill.lower())

    common_skills = [s for s in common_skills if s.lower() not in asked_about]
    skill_gaps = [s for s in skill_gaps if s.lower() not in asked_about]
    unique_resume = [s for s in unique_resume if s.lower() not in asked_about]

    questions = {
        "technical_skills": [],
        "problem_solving": [],
        "system_design": [],
        "behavioral": [],
        "situational": [],
        "communication": [],
        "cs_fundamentals": [],
    }

    # ── Technical Skills ──
    for skill in common_skills[:5]:
        questions["technical_skills"].extend([
            f"I see you have experience with {skill}. Can you describe a real project where you used {skill} and what challenges you faced?",
            f"How would you rate your proficiency in {skill}? Walk me through the most complex thing you've built using it.",
            f"What are some best practices you follow when working with {skill}?",
            f"Can you explain a scenario where {skill} was the right choice over alternatives, and why?",
            f"What's the most interesting problem you've solved using {skill}?",
        ])

    for skill in skill_gaps[:4]:
        questions["technical_skills"].extend([
            f"This role requires {skill}. What is your experience with it, and how comfortable would you be working with it?",
            f"The job description mentions {skill} as a key requirement. Have you had any exposure to it or something similar?",
            f"How would you go about learning {skill} if you were given a two-week onboarding period?",
        ])

    for skill in unique_resume[:3]:
        questions["technical_skills"].extend([
            f"Your resume mentions {skill}. How do you think that experience would apply to this role?",
            f"Tell me about your most significant work with {skill}. What impact did it have?",
        ])

    for proj in projects[:3]:
        questions["technical_skills"].extend([
            f"Tell me about the technical architecture behind '{proj[:60]}'. What tech stack did you use and why?",
            f"What were the key technical decisions you made while building '{proj[:60]}'?",
        ])

    # ── Problem Solving ── (adjusted by experience level)
    main_skills = (common_skills + jd_skills)[:4]
    skill_mention = main_skills[0] if main_skills else "your tech stack"
    skill_mention_2 = main_skills[1] if len(main_skills) > 1 else skill_mention

    if experience_level == "fresher":
        questions["problem_solving"].extend([
            f"Walk me through how you would debug a basic error in a {skill_mention} application.",
            f"How would you approach solving a coding problem you've never seen before?",
            f"Tell me about a bug you encountered in one of your projects. How did you fix it?",
            f"Explain your approach to breaking down a complex problem into smaller steps.",
        ])
    elif experience_level == "senior":
        questions["problem_solving"].extend([
            f"Tell me about a time you had to make a critical architectural decision under time pressure involving {skill_mention}. What trade-offs did you consider?",
            f"Describe a production performance issue you diagnosed and resolved. Walk me through the root cause analysis.",
            f"How do you approach debugging a distributed system issue where {skill_mention} is one of many components?",
        ])
    else:
        questions["problem_solving"].extend([
            f"Tell me about the most challenging bug you encountered while working with {skill_mention}. How did you debug and resolve it?",
            f"Describe a situation where you had to optimize the performance of a system. What was the bottleneck?",
            f"Walk me through your debugging process when a {skill_mention} application is running slowly in production.",
            f"How do you approach breaking down a complex problem into smaller, manageable tasks with {skill_mention_2}?",
        ])

    for proj in projects[:2]:
        questions["problem_solving"].append(
            f"In your project '{proj[:60]}', what was the hardest technical problem you solved and what was your approach?"
        )

    for achievement in achievements[:2]:
        questions["problem_solving"].append(
            f"You mentioned '{achievement[:70]}' -- can you walk me through the problem-solving process behind that?"
        )

    # ── System Design ── (adjusted by experience level)
    if experience_level in ("senior", "mid") and main_skills:
        skill_list = ", ".join(main_skills[:3])
        questions["system_design"].extend([
            f"If you were to design a scalable system using {skill_list}, what architecture would you choose and why?",
            f"How would you design a notification system using {main_skills[0]}? Consider scalability and reliability.",
            f"How would you design a microservices architecture using {skill_list}? How would you handle service communication?",
            f"Design a caching strategy for a {main_skills[0]}-based application. What layers would you cache at?",
        ])
        for proj in projects[:2]:
            questions["system_design"].append(
                f"If you had to rebuild '{proj[:60]}' to handle 100x the traffic, what architectural changes would you make?"
            )
    elif experience_level == "fresher" and main_skills:
        questions["system_design"].extend([
            f"How would you design a simple web application using {main_skills[0]}? Walk me through the high-level components.",
            f"If you were building a basic {main_skills[0]} app that needed to store user data, what would the architecture look like?",
            "How would you design a URL shortening service at a basic level?",
        ])
    else:
        skill_list = ", ".join(main_skills[:3]) if main_skills else "your tech stack"
        questions["system_design"].extend([
            f"How would you design a system using {skill_list} that needs to scale from 100 to 100,000 users?",
            "Walk me through how you would design a feature from scratch -- from requirements to deployment.",
            "How would you design a real-time chat application? What technologies and patterns would you use?",
        ])

    # ── Behavioral ──
    questions["behavioral"].extend([
        "Tell me about a time when you had to learn a new technology quickly for a project. How did you approach it?",
        "Describe a situation where you disagreed with your team's technical approach. What happened?",
        "Can you share an example of when you received constructive criticism on your code? How did you handle it?",
        "Describe a project that failed or didn't meet expectations. What did you learn from it?",
        "Tell me about a time when you had to balance multiple priorities or competing deadlines.",
    ])

    for proj in projects[1:3]:
        questions["behavioral"].append(
            f"Tell me about your experience working on '{proj[:60]}'. What was your role and biggest contribution?"
        )

    for role in roles[:2]:
        questions["behavioral"].append(
            f"During your time as '{role[:60]}', what was the most impactful thing you accomplished?"
        )

    # ── Situational ──
    role_context = ", ".join(main_skills[:2]) if main_skills else "your tech stack"
    questions["situational"].extend([
        f"Imagine you join our team and find the existing {role_context} codebase has significant technical debt. How would you prioritize fixing it?",
        f"If a production system built with {role_context} goes down at 2 AM, walk me through your incident response.",
        f"Suppose you discover a security vulnerability in the {skill_mention} codebase right before a major release. What steps do you take?",
        f"You're asked to estimate a feature that you've never built before using {skill_mention}. How would you approach it?",
    ])

    # ── Communication ──
    questions["communication"].extend([
        f"How would you explain {skill_mention} to a non-technical stakeholder who needs to understand its value?",
        "Describe your approach to writing technical documentation. Why do you think it's important?",
        "How do you typically handle code reviews -- both giving and receiving feedback?",
        f"If you had to present the architecture of a {skill_mention} project to a mixed audience, how would you approach it?",
    ])

    # ── CS Fundamentals ── (CHANGE 6)
    questions["cs_fundamentals"] = _get_cs_fundamentals_questions(cs_topics, experience_level)

    logger.info("Built question pool: %s",
                {t: len(qs) for t, qs in questions.items() if qs})

    return questions


# ═══════════════════════════════════
#  FOLLOW-UP QUESTION GENERATION
# ═══════════════════════════════════


def _generate_follow_up_question(last_question, last_answer, topic, experience_level):
    """
    Generate a follow-up question for a short or vague answer.
    Uses Gemini if available, otherwise returns a template follow-up.
    """
    word_count = len(last_answer.split()) if last_answer else 0

    prompt = f"""You are a senior technical interviewer. The candidate gave a very short or vague answer.
Ask a follow-up question that probes deeper into the same topic.

Previous question: {last_question}
Candidate's answer: {last_answer}
Topic: {topic}
Experience level: {experience_level}

Generate ONE follow-up question that:
- Asks for a specific example or deeper explanation
- Is encouraging, not confrontational
- References their answer

Return ONLY a JSON object:
{{"question": "your follow-up question", "topic": "{topic}"}}"""

    data = call_llm_json(prompt)
    if data and data.get("question"):
        logger.info("Generated AI follow-up question for topic '%s'", topic)
        return data["question"]

    # Template follow-ups
    followups = [
        f"Can you elaborate on that with a specific example from your experience?",
        f"That's interesting -- could you walk me through the details of how you did that?",
        f"Can you explain that in more depth? What was the specific implementation or approach?",
        f"Could you give me a concrete example of when you applied that in a real project?",
        f"I'd like to understand that better. Can you describe the step-by-step process?",
    ]

    rng = random.Random(hash(last_answer) if last_answer else 42)
    return rng.choice(followups)


# ═══════════════════════════════════
#  QUESTION GENERATORS
# ═══════════════════════════════════


def generate_first_question(resume_text, jd_text, skills=None):
    """
    Generate the opening interview question.
    Always starts with a natural 'tell me about yourself' style question.
    Returns: { "question": str, "topic": str, "question_number": 1 }
    """
    skills_short = _clean_skills(skills)
    skills_str = ", ".join(skills_short[:5])
    experience_level = detect_experience_level(resume_text)

    prompt = f"""You are a professional AI interviewer conducting a technical interview.

JOB REQUIREMENTS: {jd_text[:500]}
KEY SKILLS: {skills_str}
CANDIDATE EXPERIENCE LEVEL: {experience_level.upper()}

Generate the OPENING interview question. This should be a warm, professional question like:
- "Tell me about yourself and your journey in software development."
- "Walk me through your background and what brought you to apply for this role."

Do NOT list skills or JD requirements in the question. Keep it natural and conversational.
If the candidate is a fresher, be welcoming and ask about their learning journey and projects.

Return ONLY a JSON object:
{{
  "question": "Your opening question here",
  "topic": "communication"
}}"""

    data = call_llm_json(prompt)
    if data and data.get("question"):
        question = data["question"]
        logger.info("First question generated via Gemini: %s", question[:80])
        return {
            "question": question,
            "topic": data.get("topic", "communication"),
            "question_number": 1,
        }

    # ─── Smart fallback ───
    logger.info("Using fallback for first question generation")
    resume_skills = _extract_skills_from_text(resume_text)
    projects = _extract_projects_from_resume(resume_text)
    roles = _extract_companies_and_roles(resume_text)

    intro_options = []

    if skills_short and skills_short[0] != "relevant technologies":
        skill_hint = ", ".join(skills_short[:3])
        intro_options.extend([
            f"Welcome! Tell me about yourself, your professional background in {skill_hint}, and what excites you about this role.",
            f"Thanks for joining! I'd love to hear about your journey as a developer, especially your experience with {skill_hint}.",
        ])

    if projects:
        proj = projects[0][:60]
        intro_options.extend([
            f"Welcome! I noticed you've worked on interesting projects like '{proj}'. Tell me about yourself and your journey building things like that.",
        ])

    if roles:
        role = roles[0][:60]
        intro_options.append(
            f"Welcome! I see you've been a '{role}'. Tell me about your professional journey and what brought you here."
        )

    if resume_skills:
        skill_hint = ", ".join(resume_skills[:3])
        intro_options.append(
            f"Hi! Your background with {skill_hint} looks interesting. Walk me through your career journey."
        )

    if not intro_options:
        intro_options = [
            "Welcome! Let's start by getting to know you. Tell me about your professional background and what excites you about this role.",
            "Thanks for joining! Walk me through your background, the projects you're most proud of, and what brings you here today.",
        ]

    seed = int(hashlib.md5((resume_text or "").encode()).hexdigest(), 16) % (2**31)
    rng = random.Random(seed)
    question = rng.choice(intro_options)

    logger.info("Fallback first question selected: %s", question[:80])
    return {
        "question": question,
        "topic": "communication",
        "question_number": 1,
    }


def generate_next_question(
    conversation_history,
    topics_covered,
    resume_text,
    jd_text,
    skills=None,
    question_number=2,
    difficulty="medium",
):
    """
    Generate the next adaptive question based on the candidate's previous answer.
    Uses Gemini for AI-generated questions with intelligent fallback.

    Returns: { "question": str, "topic": str, "question_number": int,
               "should_end": bool, "difficulty": str }
    """
    skills_short = _clean_skills(skills) if skills else []
    skills_str = ", ".join(skills_short[:5]) if skills_short else "relevant technologies"
    remaining_topics = [t for t in INTERVIEW_TOPICS if t not in topics_covered]
    experience_level = detect_experience_level(resume_text)

    logger.info("=== Generating Q%d === difficulty=%s, experience=%s, topics_covered=%s",
                question_number, difficulty, experience_level, topics_covered)

    # ── Dynamic termination ──
    should_end, end_reason = _should_end_interview(
        conversation_history, topics_covered, question_number
    )
    if should_end:
        topic_confidence = _compute_topic_confidence(conversation_history)
        overall_conf = sum(topic_confidence.values()) / len(topic_confidence) if topic_confidence else 0
        logger.info(
            "Interview ending at Q%d: %s | Topic confidence: %s",
            question_number, end_reason,
            {t: f"{c:.0%}" for t, c in topic_confidence.items()}
        )
        return {
            "question": None,
            "topic": None,
            "question_number": question_number,
            "should_end": True,
            "difficulty": difficulty,
            "final_analytics": {
                "overall_confidence": round(overall_conf, 3),
                "topic_confidence": {t: round(c, 3) for t, c in topic_confidence.items()},
                "end_reason": end_reason,
            },
        }

    # ── Check for follow-up (CHANGE 7: short answer detection) ──
    should_followup, reason, last_score = _should_follow_up(conversation_history)
    last_topic = conversation_history[-1]["topic"] if conversation_history else None
    consecutive_same = sum(
        1 for e in conversation_history[-MAX_SAME_TOPIC:]
        if e["topic"] == last_topic
    )

    logger.info("Follow-up check: follow_up=%s reason='%s' score=%d", should_followup, reason, last_score)

    # If short/poor answer and not too many same-topic questions, generate a follow-up
    if should_followup and last_topic and consecutive_same < MAX_SAME_TOPIC:
        last_entry = conversation_history[-1]
        followup_q = _generate_follow_up_question(
            last_entry.get("question", ""),
            last_entry.get("answer", ""),
            last_topic,
            experience_level,
        )
        logger.info("Follow-up question [Q%d, %s]: %s", question_number, last_topic, followup_q[:80])
        return {
            "question": followup_q,
            "topic": last_topic,
            "question_number": question_number,
            "should_end": False,
            "difficulty": difficulty,
        }

    # ── Build conversation context for Gemini ──
    conv_text = ""
    for entry in conversation_history:
        conv_text += f"\nQ ({entry['topic']}): {entry['question']}\n"
        conv_text += f"A: {entry['answer']}\n"

    topic_conf = _compute_topic_confidence(conversation_history)
    weak_topics_list = [t for t in INTERVIEW_TOPICS if topic_conf.get(t, 0) < 0.4 and t not in topics_covered[:1]]

    # Extract resume data for context
    resume_skills = _extract_skills_from_text(resume_text)
    cs_topics = _extract_cs_topics_from_resume(resume_text)

    # Build Gemini prompt
    prompt = f"""You are a senior software engineer interviewer conducting a real-world adaptive interview.
You behave like a real interviewer -- asking about the candidate's projects, skills, and fundamentals.

JOB: {jd_text[:500]}
KEY SKILLS: {skills_str}
CANDIDATE EXPERIENCE LEVEL: {experience_level.upper()}
CANDIDATE RESUME SKILLS: {', '.join(resume_skills[:10])}
CANDIDATE CS TOPICS: {', '.join(cs_topics) if cs_topics else 'Not specified'}
CURRENT DIFFICULTY LEVEL: {difficulty.upper()} -- {'Ask basic/definition questions.' if difficulty == 'easy' else 'Ask scenario-based, applied questions.' if difficulty == 'medium' else 'Ask deep architectural, trade-off, and edge-case questions.'}

RULES:
1. If the candidate's last answer was WEAK - ask a follow-up to probe deeper on the SAME topic
2. If the answer was STRONG - move to a new uncovered topic
3. Topics already covered: {json.dumps(topics_covered)}
4. Topics still needed: {json.dumps(remaining_topics)}
5. Available topics: {json.dumps(INTERVIEW_TOPICS)}
6. Weak areas to probe: {json.dumps(weak_topics_list) if weak_topics_list else '[]'}
7. {"IMPORTANT: Switch to a different topic now." if consecutive_same >= MAX_SAME_TOPIC else ""}
8. This is question {question_number}. The interview continues until confident in the candidate's abilities.
9. Ask about specific projects or experiences from the candidate's resume.
10. For FRESHER candidates: focus on DSA basics, OS basics, DBMS basics, and their projects.
11. For SENIOR candidates: focus on system design, scalability, architecture, and trade-offs.
12. If candidate mentions OS/DBMS/CN/DSA topics, ask CS fundamentals questions.
13. Ask only ONE clear question. Keep it conversational and professional.
14. Reference specific projects or technologies from the resume.

Return ONLY a JSON object:
{{"question": "Your next question", "topic": "one_of_the_topics"}}"""

    full_prompt = f"{prompt}\n\nInterview so far:\n{conv_text}\n\nCandidate resume:\n{resume_text[:1500]}"

    data = call_llm_json(full_prompt)
    if data and data.get("question"):
        topic = data.get("topic", "technical_skills")
        if topic not in INTERVIEW_TOPICS:
            topic = remaining_topics[0] if remaining_topics else "technical_skills"
        question = data["question"]
        logger.info("Gemini next question [Q%d, %s, %s]: %s", question_number, topic, difficulty, question[:80])
        return {
            "question": question,
            "topic": topic,
            "question_number": question_number,
            "should_end": False,
            "difficulty": difficulty,
        }

    # ─── Smart Fallback ───
    logger.info("Using fallback for question %d generation", question_number)

    jd_skills = skills_short if skills_short and skills_short[0] != "relevant technologies" else _extract_skills_from_text(jd_text)

    question_pool = _build_skill_questions(
        jd_skills=jd_skills,
        resume_skills=resume_skills,
        resume_text=resume_text,
        topics_covered=topics_covered,
        conversation_history=conversation_history,
        experience_level=experience_level,
    )

    # ── Topic selection ──
    if consecutive_same >= MAX_SAME_TOPIC and remaining_topics:
        candidate_topics = [t for t in remaining_topics if t != last_topic]
        fallback_topic = candidate_topics[0] if candidate_topics else remaining_topics[0]
        logger.info("Forced topic switch to '%s' (max same topic reached)", fallback_topic)
    elif remaining_topics:
        # Prefer uncovered topics, especially cs_fundamentals if resume mentions CS
        if "cs_fundamentals" in remaining_topics and cs_topics:
            fallback_topic = "cs_fundamentals"
        else:
            fallback_topic = remaining_topics[0]
    else:
        fallback_topic = "technical_skills"

    logger.info("Selected topic: %s", fallback_topic)

    # Pick a question from the pool
    available = question_pool.get(fallback_topic, [])

    asked_questions = set()
    for entry in conversation_history:
        asked_questions.add(entry["question"].lower().strip())

    available = [q for q in available if q.lower().strip() not in asked_questions]

    seed = int(hashlib.md5((resume_text or "").encode()).hexdigest(), 16) % (2**31)
    rng = random.Random(seed + question_number * 7919)

    if available:
        question = rng.choice(available)
    else:
        skill_mention = jd_skills[0] if jd_skills else (resume_skills[0] if resume_skills else "your core technologies")
        diff_fallbacks = {
            "easy": [
                f"What is {skill_mention} and when would you use it?",
                f"Can you explain the basic concepts behind {skill_mention}?",
            ],
            "medium": [
                f"Tell me more about your hands-on experience with {skill_mention}.",
                f"Can you walk me through a project where {skill_mention} played a critical role?",
            ],
            "hard": [
                f"What are the performance trade-offs in {skill_mention} at scale?",
                f"Walk me through an architectural decision involving {skill_mention} -- what alternatives did you consider?",
            ],
        }
        question = rng.choice(diff_fallbacks.get(difficulty, diff_fallbacks["medium"]))

    logger.info("Generated question [Q%d, %s, difficulty=%s]: %s", question_number, fallback_topic, difficulty, question[:80])

    return {
        "question": question,
        "topic": fallback_topic,
        "question_number": question_number,
        "should_end": False,
        "difficulty": difficulty,
    }
