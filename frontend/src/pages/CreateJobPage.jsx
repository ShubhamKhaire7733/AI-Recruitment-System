import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import ThemeToggle from "../components/ThemeToggle";
import api from "../config/axios";
import "./Dashboard.css";

export default function CreateJobPage() {
    const { user, logout } = useAuth();
    const navigate = useNavigate();

    const [title, setTitle] = useState("");
    const [description, setDescription] = useState("");
    const [skills, setSkills] = useState([]);
    const [skillInput, setSkillInput] = useState("");
    const [requiredYears, setRequiredYears] = useState("");
    const [requiredDegree, setRequiredDegree] = useState("");
    const [preferredField, setPreferredField] = useState("");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);

    const addSkill = () => {
        const s = skillInput.trim();
        if (s && !skills.includes(s)) {
            setSkills([...skills, s]);
            setSkillInput("");
        }
    };

    const handleSkillKeyDown = (e) => {
        if (e.key === "Enter" || e.key === ",") {
            e.preventDefault();
            addSkill();
        }
        if (e.key === "Backspace" && !skillInput && skills.length > 0) {
            setSkills(skills.slice(0, -1));
        }
    };

    const removeSkill = (idx) => {
        setSkills(skills.filter((_, i) => i !== idx));
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!title.trim()) {
            setError("Job title is required");
            return;
        }

        setLoading(true);
        setError(null);

        try {
            const payload = {
                title: title.trim(),
                description: description.trim(),
                required_skills: skills,
                required_years: requiredYears ? parseInt(requiredYears, 10) : null,
                required_degree: requiredDegree || null,
                preferred_field: preferredField.trim() || null,
            };
            const res = await api.post("/api/jobs", payload);
            navigate(`/jobs/${res.data.job._id}`);
        } catch (err) {
            setError(err.response?.data?.message || "Failed to create job");
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="dash-root">
            <nav className="dash-nav">
                <div className="dash-nav-left">
                    <Link to="/dashboard" className="dash-nav-logo">
                        <div className="dash-nav-logo-icon">Ai</div>
                        <span className="dash-nav-logo-text">AiCruiter</span>
                    </Link>
                    <div className="dash-nav-links">
                        <Link to="/dashboard" className="dash-nav-link">Dashboard</Link>
                    </div>
                </div>
                <div className="dash-nav-right">
                    <ThemeToggle />
                    <div className="dash-user-badge">👤 {user?.name || user?.email}</div>
                    <button className="dash-logout-btn" onClick={() => { logout(); navigate("/"); }}>Logout</button>
                </div>
            </nav>

            <div className="dash-container">
                <div className="dash-page-header">
                    <div>
                        <h1>Create Job Description</h1>
                        <p>Define the role and requirements to score resumes against</p>
                    </div>
                    <Link to="/dashboard" className="dash-btn-outline">← Back</Link>
                </div>

                {error && <div className="dash-error">{error}</div>}

                <form className="dash-form" onSubmit={handleSubmit}>
                    <div className="dash-form-group">
                        <label>Job Title *</label>
                        <input
                            className="dash-input"
                            type="text"
                            placeholder="e.g. Full Stack Developer"
                            value={title}
                            onChange={(e) => setTitle(e.target.value)}
                            required
                        />
                    </div>

                    <div className="dash-form-group">
                        <label>Job Description <small>(optional)</small></label>
                        <textarea
                            className="dash-textarea"
                            placeholder="Describe the role, responsibilities, and what you're looking for..."
                            value={description}
                            onChange={(e) => setDescription(e.target.value)}
                        />
                    </div>

                    <div className="dash-form-group">
                        <label>Required Skills <small>(press Enter or comma to add)</small></label>
                        <div className="dash-skills-input" onClick={() => document.getElementById("skill-input").focus()}>
                            {skills.map((s, i) => (
                                <span key={i} className="dash-skill-tag">
                                    {s}
                                    <button type="button" onClick={() => removeSkill(i)}>×</button>
                                </span>
                            ))}
                            <input
                                id="skill-input"
                                type="text"
                                placeholder={skills.length === 0 ? "Type a skill and press Enter..." : ""}
                                value={skillInput}
                                onChange={(e) => setSkillInput(e.target.value)}
                                onKeyDown={handleSkillKeyDown}
                                onBlur={addSkill}
                            />
                        </div>
                    </div>

                    <div className="dash-form-row">
                        <div className="dash-form-group">
                            <label>Required Years of Exp <small>(optional)</small></label>
                            <input
                                className="dash-input"
                                type="number"
                                min="0"
                                placeholder="e.g. 3"
                                value={requiredYears}
                                onChange={(e) => setRequiredYears(e.target.value)}
                            />
                        </div>

                        <div className="dash-form-group">
                            <label>Required Degree <small>(optional)</small></label>
                            <select
                                className="dash-select"
                                value={requiredDegree}
                                onChange={(e) => setRequiredDegree(e.target.value)}
                            >
                                <option value="">Any</option>
                                <option value="diploma">Diploma</option>
                                <option value="associate">Associate</option>
                                <option value="bachelors">Bachelors</option>
                                <option value="masters">Masters</option>
                                <option value="doctorate">Doctorate</option>
                            </select>
                        </div>
                    </div>

                    <div className="dash-form-group">
                        <label>Preferred Field of Study <small>(optional)</small></label>
                        <input
                            className="dash-input"
                            type="text"
                            placeholder="e.g. Computer Science"
                            value={preferredField}
                            onChange={(e) => setPreferredField(e.target.value)}
                        />
                    </div>

                    <button
                        type="submit"
                        className="dash-btn-primary"
                        disabled={loading}
                        style={{ width: "100%", justifyContent: "center", padding: "0.75rem" }}
                    >
                        {loading ? "Creating..." : "Create Job Description"}
                    </button>
                </form>
            </div>
        </div>
    );
}
