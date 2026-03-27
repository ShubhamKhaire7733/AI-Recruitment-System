import React from "react";
import { useEffect, useState, useRef } from "react";
import { Link, useParams, useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import ThemeToggle from "../components/ThemeToggle";
import api from "../config/axios";
import "./Dashboard.css";

export default function JobDetailPage() {
    const { jobId } = useParams();
    const { user, logout } = useAuth();
    const navigate = useNavigate();
    const fileRef = useRef(null);

    const [job, setJob] = useState(null);
    const [candidates, setCandidates] = useState([]);
    const [loading, setLoading] = useState(true);
    const [analyzing, setAnalyzing] = useState(false);
    const [error, setError] = useState(null);
    const [success, setSuccess] = useState(null);
    const [selectedFile, setSelectedFile] = useState(null);
    const [startingInterview, setStartingInterview] = useState({});
    const [scheduleModal, setScheduleModal] = useState(null); // candidate obj or null
    const [scheduleForm, setScheduleForm] = useState({ email: "", name: "", datetime: "" });
    const [scheduling, setScheduling] = useState(false);
    const [scheduleSuccess, setScheduleSuccess] = useState(null);
    const [reportModal, setReportModal] = useState(null); // candidate obj or null

    useEffect(() => {
        fetchJob();
    }, [jobId]);

    const fetchJob = async () => {
        try {
            setLoading(true);
            const res = await api.get(`/api/jobs/${jobId}`);
            setJob(res.data.job);
            setCandidates(res.data.candidates || []);
        } catch (err) {
            setError(err.response?.data?.message || "Failed to load job");
        } finally {
            setLoading(false);
        }
    };

    const handleFileSelect = (e) => {
        const file = e.target.files[0];
        if (file) setSelectedFile(file);
    };

    const handleAnalyze = async () => {
        if (!selectedFile) return;

        setAnalyzing(true);
        setError(null);
        setSuccess(null);

        try {
            const formData = new FormData();
            formData.append("file", selectedFile);

            const res = await api.post(`/api/jobs/${jobId}/analyze`, formData, {
                headers: { "Content-Type": "multipart/form-data" },
                timeout: 120000, // 2 min timeout for large batches
            });

            setSuccess(res.data.message);
            setSelectedFile(null);
            if (fileRef.current) fileRef.current.value = "";

            // Refresh to get candidates from DB
            fetchJob();
        } catch (err) {
            setError(err.response?.data?.message || "Analysis failed. Check the backend logs.");
        } finally {
            setAnalyzing(false);
        }
    };

    const handleDelete = async () => {
        if (!window.confirm("Delete this job and all its candidates?")) return;
        try {
            await api.delete(`/api/jobs/${jobId}`);
            navigate("/dashboard");
        } catch (err) {
            setError("Failed to delete job");
        }
    };

    const handleStartInterview = async (candidateId) => {
        setStartingInterview(prev => ({ ...prev, [candidateId]: true }));
        try {
            const res = await api.post("/api/interviews/start", {
                job_id: jobId,
                candidate_id: candidateId,
            });
            setSuccess("Interview session created! Redirecting...");
            navigate(`/interview/${res.data.interview_id}`);
        } catch (err) {
            setError(err.response?.data?.message || "Failed to start interview");
        } finally {
            setStartingInterview(prev => ({ ...prev, [candidateId]: false }));
        }
    };

    const handleOpenSchedule = (candidate) => {
        setScheduleModal(candidate);
        setScheduleForm({
            email: candidate.candidate_email || candidate.interview_email || "",
            name: candidate.filename?.replace(".pdf", "").replace(/_/g, " ") || "",
            datetime: "",
        });
        setScheduleSuccess(null);
    };

    const handleScheduleInterview = async (e) => {
        e.preventDefault();
        if (!scheduleForm.email || !scheduleForm.datetime) return;

        setScheduling(true);
        setError(null);

        try {
            const res = await api.post("/api/interviews/schedule", {
                job_id: jobId,
                candidate_id: scheduleModal._id,
                candidate_email: scheduleForm.email,
                candidate_name: scheduleForm.name,
                scheduled_at: scheduleForm.datetime,
                timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
            });

            const msg = res.data.email_sent
                ? `✅ Interview scheduled! Invitation sent to ${scheduleForm.email}`
                : `✅ Interview scheduled! ⚠️ Email not sent: ${res.data.email_message}`;

            setScheduleSuccess(msg);
            setSuccess(msg);
            fetchJob(); // refresh candidate data

            // Close modal after 2 seconds
            setTimeout(() => setScheduleModal(null), 2000);
        } catch (err) {
            setError(err.response?.data?.message || "Failed to schedule interview");
        } finally {
            setScheduling(false);
        }
    };

    const getScoreClass = (score) => {
        if (score >= 70) return "high";
        if (score >= 45) return "med";
        return "low";
    };

    const getDecisionClass = (decision) => {
        if (!decision) return "pass";
        return decision.toLowerCase().replace(/\s/g, "-");
    };

    const getInterviewStatusBadge = (c) => {
        if (c.interview_completed) {
            return (
                <div style={{ display: "flex", flexDirection: "column", gap: "0.2rem", alignItems: "flex-start" }}>
                    <span className="interview-status-badge interview-status-completed">✅ Completed</span>
                    {c.interview_score != null && (
                        <span style={{ fontSize: "0.72rem", color: "rgba(255,255,255,0.5)" }}>
                            Score: {c.interview_score}/10
                        </span>
                    )}
                </div>
            );
        }
        if (c.interview_scheduled) {
            return <span className="interview-status-badge interview-status-scheduled">🔵 Scheduled</span>;
        }
        return <span className="interview-status-badge interview-status-none">— Not Scheduled</span>;
    };

    const getRecommendationClass = (rec) => {
        if (!rec) return "rec-none";
        const lower = rec.toLowerCase();
        if (lower.includes("strong hire")) return "rec-strong-hire";
        if (lower.includes("hire")) return "rec-hire";
        if (lower.includes("consider")) return "rec-consider";
        if (lower.includes("pass")) return "rec-pass";
        return "rec-none";
    };

    const getRankClass = (rank) => {
        if (rank === 1) return "rank-1";
        if (rank === 2) return "rank-2";
        if (rank === 3) return "rank-3";
        return "rank-other";
    };

    if (loading) {
        return (
            <div className="dash-root">
                <div className="dash-loading" style={{ minHeight: "100vh" }}>
                    <div className="dash-spinner" />
                    <span>Loading job details...</span>
                </div>
            </div>
        );
    }

    if (!job) {
        return (
            <div className="dash-root">
                <div className="dash-container">
                    <div className="dash-error">Job not found</div>
                    <Link to="/dashboard" className="dash-btn-outline">← Back to Dashboard</Link>
                </div>
            </div>
        );
    }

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
                {/* ── Job Header ── */}
                <div className="job-detail-header">
                    <Link to="/dashboard" className="dash-btn-outline" style={{ marginBottom: "1rem", display: "inline-flex" }}>← Back</Link>
                    <h1>{job.title}</h1>
                    {job.description && <p style={{ color: "rgba(255,255,255,0.5)", marginTop: "0.3rem" }}>{job.description}</p>}

                    {job.required_skills?.length > 0 && (
                        <div className="dash-card-skills" style={{ marginTop: "0.75rem" }}>
                            {job.required_skills.map((s, i) => (
                                <span key={i} className="dash-card-skill">{s}</span>
                            ))}
                        </div>
                    )}

                    <div className="dash-card-meta" style={{ marginTop: "0.5rem" }}>
                        {job.required_years && <span>📅 {job.required_years}+ years required</span>}
                        {job.required_degree && <span>🎓 {job.required_degree} required</span>}
                        <span>📄 {job.candidate_count || 0} candidates analyzed</span>
                    </div>

                    <div className="job-detail-actions">
                        <button className="dash-btn-danger" onClick={handleDelete}>🗑 Delete Job</button>
                    </div>
                </div>

                {error && <div className="dash-error">{error}</div>}
                {success && <div className="dash-success">{success}</div>}

                {/* ── Upload Area ── */}
                <div
                    className="upload-area"
                    onClick={() => fileRef.current?.click()}
                >
                    <input
                        ref={fileRef}
                        type="file"
                        accept=".zip"
                        style={{ display: "none" }}
                        onChange={handleFileSelect}
                    />
                    <div className="upload-area-icon">📁</div>
                    {selectedFile ? (
                        <p><strong>{selectedFile.name}</strong> ({(selectedFile.size / 1024).toFixed(0)} KB)</p>
                    ) : (
                        <p>Click to upload a <strong>.zip</strong> file containing candidate resumes (PDFs)</p>
                    )}
                </div>

                {selectedFile && (
                    <button
                        className="dash-btn-primary"
                        onClick={handleAnalyze}
                        disabled={analyzing}
                        style={{ width: "100%", justifyContent: "center", padding: "0.75rem", marginBottom: "2rem" }}
                    >
                        {analyzing ? (
                            <>
                                <div className="dash-spinner" style={{ width: 18, height: 18, borderWidth: 2 }} />
                                Analyzing resumes... This may take a moment
                            </>
                        ) : (
                            `🚀 Analyze ${selectedFile.name}`
                        )}
                    </button>
                )}

                {/* ── Candidates Table ── */}
                {candidates.length > 0 && (
                    <div className="candidates-section">
                        <h2>Candidate Rankings ({candidates.length})</h2>
                        <div className="candidates-table-wrap">
                            <table className="candidates-table">
                                <thead>
                                    <tr>
                                        <th>Rank</th>
                                        <th>Resume</th>
                                        <th>Email</th>
                                        <th>Score</th>
                                        <th>AI Check</th>
                                        <th>Skills Match</th>
                                        <th>Experience</th>
                                        <th>Education</th>
                                        <th>Decision</th>
                                        <th>Interview</th>
                                         <th>Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {candidates.map((c) => (
                                        <React.Fragment key={c._id}>
                                            <tr>
                                                <td>
                                                    <span className={`rank-badge ${getRankClass(c.rank)}`}>
                                                        {c.rank}
                                                    </span>
                                                </td>
                                                <td style={{ fontWeight: 500 }}>
                                                    {c.filename}
                                                </td>
                                                <td style={{ fontSize: "0.82rem", color: "rgba(255,255,255,0.7)" }}>
                                                    {c.candidate_email || <span style={{ color: "rgba(255,255,255,0.3)" }}>—</span>}
                                                </td>
                                                <td>
                                                    <div className="score-bar-wrap">
                                                        <span style={{ fontWeight: 600, minWidth: 38 }}>
                                                            {c.total_score?.toFixed(1) || "0"}
                                                        </span>
                                                        <div className="score-bar">
                                                            <div
                                                                className={`score-bar-fill ${getScoreClass(c.total_score)}`}
                                                                style={{ width: `${Math.min(c.total_score || 0, 100)}%` }}
                                                            />
                                                        </div>
                                                    </div>
                                                </td>
                                                <td>
                                                    {c.ai_detection?.classification === "likely_ai" ? (
                                                        <span className="ai-badge ai-flag" title={`AI Score: ${c.ai_detection.ai_score}`}>
                                                            🤖 AI Detected
                                                        </span>
                                                    ) : c.ai_detection?.classification === "uncertain" ? (
                                                        <span className="ai-badge ai-warn" title={`AI Score: ${c.ai_detection.ai_score}`}>
                                                            ⚠️ Uncertain
                                                        </span>
                                                    ) : (
                                                        <span className="ai-badge ai-ok" title={`AI Score: ${c.ai_detection?.ai_score || 0}`}>
                                                            ✅ Human
                                                        </span>
                                                    )}
                                                </td>
                                                <td>
                                                    {c.skills?.match_percentage != null
                                                        ? `${c.skills.match_percentage.toFixed(0)}%`
                                                        : "—"}
                                                </td>
                                                <td>
                                                    {c.experience?.years_of_experience != null
                                                        ? `${c.experience.years_of_experience} yrs`
                                                        : "—"}
                                                </td>
                                                <td>
                                                    {c.education?.degree_level || "—"}
                                                </td>
                                                <td>
                                                     <span className={`decision-badge ${getDecisionClass(c.recommendation?.decision)}`}>
                                                        {c.recommendation?.decision || "N/A"}
                                                    </span>
                                                </td>
                                                <td>
                                                    {getInterviewStatusBadge(c)}
                                                </td>
                                                <td>
                                                    <div style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
                                                        {c.interview_completed && (
                                                            <button
                                                                className="dash-btn-primary"
                                                                style={{ padding: "0.3rem 0.6rem", fontSize: "0.75rem" }}
                                                                onClick={() => setReportModal(c)}
                                                            >
                                                                📊 View Report
                                                            </button>
                                                        )}
                                                        <button
                                                            className="dash-btn-outline"
                                                            style={{ padding: "0.3rem 0.6rem", fontSize: "0.75rem" }}
                                                            disabled={startingInterview[c._id]}
                                                            onClick={() => handleStartInterview(c._id)}
                                                        >
                                                            {startingInterview[c._id] ? "Starting..." : c.interview_completed ? "🔁 Re-Interview" : "🎥 Start Interview"}
                                                        </button>
                                                        <button
                                                            className="dash-btn-outline"
                                                            style={{
                                                                padding: "0.3rem 0.6rem",
                                                                fontSize: "0.75rem",
                                                                background: c.interview_scheduled ? "rgba(123, 92, 255, 0.15)" : undefined,
                                                                borderColor: c.interview_scheduled ? "#7b5cff" : undefined,
                                                            }}
                                                            onClick={() => handleOpenSchedule(c)}
                                                        >
                                                            {c.interview_scheduled ? "✅ Scheduled" : "📅 Schedule"}
                                                        </button>
                                                    </div>
                                                </td>
                                            </tr>
                                        </React.Fragment>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    </div>
                )}
            </div>

            {/* ── Assessment Report Modal ── */}
            {reportModal && (
                <div
                    style={{
                        position: "fixed", inset: 0, zIndex: 1000,
                        background: "rgba(0,0,0,0.7)", backdropFilter: "blur(6px)",
                        display: "flex", alignItems: "center", justifyContent: "center",
                        padding: "1rem",
                    }}
                    onClick={(e) => { if (e.target === e.currentTarget) setReportModal(null); }}
                >
                    <div style={{
                        background: "rgba(20,20,40,0.98)",
                        border: "1px solid rgba(123,92,255,0.3)",
                        borderRadius: "20px", padding: "2rem",
                        width: "100%", maxWidth: "640px",
                        boxShadow: "0 24px 80px rgba(0,0,0,0.5)",
                        maxHeight: "90vh", overflowY: "auto",
                    }}>
                        {/* Header */}
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "1.25rem" }}>
                            <div>
                                <h2 style={{ margin: 0, fontSize: "1.3rem", color: "#fff" }}>📊 Assessment Report</h2>
                                <p style={{ margin: "0.25rem 0 0", color: "rgba(255,255,255,0.45)", fontSize: "0.82rem" }}>
                                    {reportModal.filename?.replace(".pdf", "")} • {job?.title}
                                </p>
                            </div>
                            <button
                                onClick={() => setReportModal(null)}
                                style={{
                                    background: "rgba(255,255,255,0.06)", border: "none",
                                    color: "rgba(255,255,255,0.6)", borderRadius: "8px",
                                    padding: "0.4rem 0.7rem", cursor: "pointer", fontSize: "1rem",
                                }}
                            >✕</button>
                        </div>

                        {reportModal.interview_report ? (() => {
                            const r = reportModal.interview_report;
                            const scores = [
                                { label: "Technical", value: r.technical_score },
                                { label: "Communication", value: r.communication_score },
                                { label: "Problem Solving", value: r.problem_solving_score },
                                { label: "Overall", value: r.overall_score, highlight: true },
                            ];
                            return (
                                <>
                                    {/* Recommendation badge */}
                                    <div style={{ marginBottom: "1.25rem", display: "flex", alignItems: "center", gap: "0.75rem" }}>
                                        <span className={`report-rec-badge ${getRecommendationClass(r.recommendation)}`}>
                                            {r.recommendation || "N/A"}
                                        </span>
                                        {r.source === "fallback" && (
                                            <span style={{ fontSize: "0.72rem", color: "rgba(255,255,255,0.35)" }}>(rule-based assessment)</span>
                                        )}
                                    </div>

                                    {/* Overview */}
                                    {r.overview && (
                                        <div style={{
                                            background: "rgba(123,92,255,0.08)", border: "1px solid rgba(123,92,255,0.2)",
                                            borderRadius: "10px", padding: "0.85rem 1rem", marginBottom: "1.25rem",
                                        }}>
                                            <p style={{ margin: 0, color: "rgba(255,255,255,0.8)", fontSize: "0.9rem", lineHeight: 1.6 }}>{r.overview}</p>
                                        </div>
                                    )}

                                    {/* Scores */}
                                    <div style={{ marginBottom: "1.25rem" }}>
                                        <h4 style={{ margin: "0 0 0.75rem", fontSize: "0.85rem", color: "rgba(255,255,255,0.5)", textTransform: "uppercase", letterSpacing: "0.08em" }}>Scores</h4>
                                        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.6rem" }}>
                                            {scores.map(({ label, value, highlight }) => (
                                                <div key={label} style={{
                                                    background: highlight ? "rgba(78,205,196,0.08)" : "rgba(255,255,255,0.04)",
                                                    border: highlight ? "1px solid rgba(78,205,196,0.25)" : "1px solid rgba(255,255,255,0.07)",
                                                    borderRadius: "10px", padding: "0.7rem 0.85rem",
                                                }}>
                                                    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.35rem" }}>
                                                        <span style={{ fontSize: "0.78rem", color: "rgba(255,255,255,0.55)" }}>{label}</span>
                                                        <span style={{ fontSize: "0.88rem", fontWeight: 700, color: highlight ? "#4ecdc4" : "#fff" }}>
                                                            {value ?? "—"}/10
                                                        </span>
                                                    </div>
                                                    <div style={{ height: "4px", background: "rgba(255,255,255,0.1)", borderRadius: "2px" }}>
                                                        <div style={{
                                                            height: "100%", borderRadius: "2px",
                                                            width: `${Math.min((value || 0) * 10, 100)}%`,
                                                            background: highlight ? "#4ecdc4" :
                                                                (value >= 7 ? "#2ed573" : value >= 4 ? "#ffa500" : "#ff4757"),
                                                        }} />
                                                    </div>
                                                </div>
                                            ))}
                                        </div>
                                    </div>

                                    {/* Strengths & Weaknesses */}
                                    {(r.strengths?.length > 0 || r.weaknesses?.length > 0) && (
                                        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem", marginBottom: "1.25rem" }}>
                                            {r.strengths?.length > 0 && (
                                                <div style={{ background: "rgba(46,213,115,0.07)", border: "1px solid rgba(46,213,115,0.2)", borderRadius: "10px", padding: "0.85rem" }}>
                                                    <h5 style={{ margin: "0 0 0.5rem", fontSize: "0.78rem", color: "#2ed573", textTransform: "uppercase", letterSpacing: "0.06em" }}>Strengths</h5>
                                                    <ul style={{ margin: 0, paddingLeft: "1.1rem", display: "flex", flexDirection: "column", gap: "0.25rem" }}>
                                                        {r.strengths.map((s, i) => <li key={i} style={{ color: "rgba(255,255,255,0.75)", fontSize: "0.83rem" }}>{s}</li>)}
                                                    </ul>
                                                </div>
                                            )}
                                            {r.weaknesses?.length > 0 && (
                                                <div style={{ background: "rgba(255,71,87,0.07)", border: "1px solid rgba(255,71,87,0.2)", borderRadius: "10px", padding: "0.85rem" }}>
                                                    <h5 style={{ margin: "0 0 0.5rem", fontSize: "0.78rem", color: "#ff4757", textTransform: "uppercase", letterSpacing: "0.06em" }}>Areas to Improve</h5>
                                                    <ul style={{ margin: 0, paddingLeft: "1.1rem", display: "flex", flexDirection: "column", gap: "0.25rem" }}>
                                                        {r.weaknesses.map((w, i) => <li key={i} style={{ color: "rgba(255,255,255,0.75)", fontSize: "0.83rem" }}>{w}</li>)}
                                                    </ul>
                                                </div>
                                            )}
                                        </div>
                                    )}

                                    {/* Detailed Feedback */}
                                    {r.detailed_feedback && (
                                        <div>
                                            <h4 style={{ margin: "0 0 0.6rem", fontSize: "0.85rem", color: "rgba(255,255,255,0.5)", textTransform: "uppercase", letterSpacing: "0.08em" }}>Detailed Feedback</h4>
                                            <p style={{ margin: 0, color: "rgba(255,255,255,0.7)", fontSize: "0.875rem", lineHeight: 1.7 }}>{r.detailed_feedback}</p>
                                        </div>
                                    )}
                                </>
                            );
                        })() : (
                            <div style={{ textAlign: "center", padding: "2rem", color: "rgba(255,255,255,0.4)" }}>
                                <div style={{ fontSize: "2.5rem", marginBottom: "0.75rem" }}>⏳</div>
                                <p>Assessment report not yet available for this candidate.</p>
                            </div>
                        )}
                    </div>
                </div>
            )}

            {/* ── Schedule Interview Modal ── */}
            {scheduleModal && (
                <div
                    style={{
                        position: "fixed", inset: 0, zIndex: 1000,
                        background: "rgba(0,0,0,0.6)", backdropFilter: "blur(4px)",
                        display: "flex", alignItems: "center", justifyContent: "center",
                    }}
                    onClick={(e) => { if (e.target === e.currentTarget) setScheduleModal(null); }}
                >
                    <div
                        style={{
                            background: "var(--glass-bg, rgba(30,30,50,0.95))",
                            border: "1px solid rgba(255,255,255,0.1)",
                            borderRadius: "16px", padding: "2rem",
                            width: "90%", maxWidth: "480px",
                            boxShadow: "0 20px 60px rgba(0,0,0,0.4)",
                        }}
                    >
                        <h2 style={{ margin: "0 0 0.5rem", fontSize: "1.3rem" }}>📅 Schedule Interview</h2>
                        <p style={{ color: "rgba(255,255,255,0.5)", fontSize: "0.85rem", margin: "0 0 1.5rem" }}>
                            For: <strong>{scheduleModal.filename}</strong> • {job.title}
                        </p>

                        {scheduleSuccess ? (
                            <div className="dash-success" style={{ textAlign: "center" }}>{scheduleSuccess}</div>
                        ) : (
                            <form onSubmit={handleScheduleInterview}>
                                <div style={{ marginBottom: "1rem" }}>
                                    <label style={{ display: "block", fontSize: "0.85rem", marginBottom: "0.4rem", color: "rgba(255,255,255,0.7)" }}>Candidate Name</label>
                                    <input
                                        type="text"
                                        value={scheduleForm.name}
                                        onChange={(e) => setScheduleForm({ ...scheduleForm, name: e.target.value })}
                                        placeholder="John Doe"
                                        required
                                        style={{
                                            width: "100%", padding: "0.65rem 0.8rem",
                                            background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.15)",
                                            borderRadius: "8px", color: "#fff", fontSize: "0.9rem", outline: "none",
                                        }}
                                    />
                                </div>

                                <div style={{ marginBottom: "1rem" }}>
                                    <label style={{ display: "block", fontSize: "0.85rem", marginBottom: "0.4rem", color: "rgba(255,255,255,0.7)" }}>Candidate Email</label>
                                    <input
                                        type="email"
                                        value={scheduleForm.email}
                                        onChange={(e) => setScheduleForm({ ...scheduleForm, email: e.target.value })}
                                        placeholder="candidate@email.com"
                                        required
                                        style={{
                                            width: "100%", padding: "0.65rem 0.8rem",
                                            background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.15)",
                                            borderRadius: "8px", color: "#fff", fontSize: "0.9rem", outline: "none",
                                        }}
                                    />
                                </div>

                                <div style={{ marginBottom: "1.5rem" }}>
                                    <label style={{ display: "block", fontSize: "0.85rem", marginBottom: "0.4rem", color: "rgba(255,255,255,0.7)" }}>Interview Date & Time</label>
                                    <input
                                        type="datetime-local"
                                        value={scheduleForm.datetime}
                                        onChange={(e) => setScheduleForm({ ...scheduleForm, datetime: e.target.value })}
                                        required
                                        style={{
                                            width: "100%", padding: "0.65rem 0.8rem",
                                            background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.15)",
                                            borderRadius: "8px", color: "#fff", fontSize: "0.9rem", outline: "none",
                                            colorScheme: "dark",
                                        }}
                                    />
                                </div>

                                <div style={{ display: "flex", gap: "0.75rem" }}>
                                    <button
                                        type="submit"
                                        className="dash-btn-primary"
                                        disabled={scheduling}
                                        style={{ flex: 1, justifyContent: "center", padding: "0.7rem" }}
                                    >
                                        {scheduling ? (
                                            <><div className="dash-spinner" style={{ width: 16, height: 16, borderWidth: 2 }} /> Sending...</>
                                        ) : (
                                            "📧 Send Interview Invite"
                                        )}
                                    </button>
                                    <button
                                        type="button"
                                        className="dash-btn-outline"
                                        onClick={() => setScheduleModal(null)}
                                        style={{ padding: "0.7rem 1.2rem" }}
                                    >
                                        Cancel
                                    </button>
                                </div>
                            </form>
                        )}
                    </div>
                </div>
            )}
        </div>
    );
}
