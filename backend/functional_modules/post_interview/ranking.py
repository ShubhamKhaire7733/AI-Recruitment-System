"""
Post-Interview Candidate Ranking Module.

Computes a hybrid score combining resume analysis and interview performance,
then ranks all candidates for a given job.
"""


def compute_hybrid_score(candidate, weights=None):
    """
    Compute a weighted hybrid score for a candidate.

    Args:
        candidate (dict): Candidate document from MongoDB.
        weights (dict):   Optional weight overrides.

    Returns:
        dict: { "hybrid_score": float, "components": {...}, "final_rank": None }
    """
    if weights is None:
        weights = {
            "resume_score": 0.40,       # 40% - Resume/JD fit
            "interview_score": 0.35,    # 35% - Interview performance
            "ai_penalty": 1.0,          # 100% - AI penalty applied as-is
            "skills_bonus": 0.15,       # 15% - Skills match bonus
            "experience_bonus": 0.10,   # 10% - Experience bonus
        }

    # -- Components --
    resume_score = candidate.get("total_score", 0)
    base_score = candidate.get("base_score", resume_score)

    # Interview score (0-10 from report, scaled to 0-100)
    interview_raw = candidate.get("interview_score", 0)
    interview_score = interview_raw * 10  # scale 0-10 to 0-100

    # AI penalty (already negative, e.g. -5 to -15)
    ai_det = candidate.get("ai_detection", {})
    ai_penalty = ai_det.get("penalty", 0)

    # Skills match (0-100)
    skills = candidate.get("skills", {})
    skills_match = skills.get("match_percentage", 0)

    # Experience bonus
    exp = candidate.get("experience", {})
    years = exp.get("years_of_experience", 0)
    exp_bonus = min(years * 5, 50)  # cap at 50

    # -- Hybrid Formula --
    hybrid = (
        base_score * weights["resume_score"]
        + interview_score * weights["interview_score"]
        + skills_match * weights["skills_bonus"]
        + exp_bonus * weights["experience_bonus"]
        + ai_penalty * weights["ai_penalty"]
    )

    hybrid = max(0, min(100, hybrid))

    return {
        "hybrid_score": round(hybrid, 2),
        "components": {
            "resume_score": round(base_score, 2),
            "interview_score": round(interview_score, 2),
            "skills_match": round(skills_match, 2),
            "experience_bonus": round(exp_bonus, 2),
            "ai_penalty": ai_penalty,
        },
        "weights": weights,
    }


def rank_candidates(candidates):
    """
    Rank a list of candidates by hybrid score (descending).

    Args:
        candidates (list[dict]): List of candidate documents.

    Returns:
        list[dict]: Each with added "hybrid_score", "components", and "final_rank".
    """
    scored = []
    for c in candidates:
        result = compute_hybrid_score(c)
        scored.append({
            "_id": c.get("_id"),
            "filename": c.get("filename", ""),
            "hybrid_score": result["hybrid_score"],
            "components": result["components"],
        })

    # Sort by hybrid score descending
    scored.sort(key=lambda x: x["hybrid_score"], reverse=True)

    # Assign ranks
    for i, s in enumerate(scored, 1):
        s["final_rank"] = i

    return scored
