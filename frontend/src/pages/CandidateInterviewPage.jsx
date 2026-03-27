import React, { useEffect, useState, useRef } from "react";
import { useParams } from "react-router-dom";
import api from "../config/axios";
import "./Dashboard.css";

/**
 * Public Candidate Interview Page.
 * Accessed via /candidate-interview/:token (no login required).
 * Validates the invite token, starts the interview, and handles
 * real-time speech-to-text Q&A using the Web Speech API.
 */
export default function CandidateInterviewPage() {
    const { token } = useParams();

    // ── Interview state ──
    const [status, setStatus] = useState("loading");
    const [interviewId, setInterviewId] = useState(null);
    const [candidateName, setCandidateName] = useState("Candidate");
    const [currentQuestion, setCurrentQuestion] = useState("");
    const [currentTopic, setCurrentTopic] = useState("");
    const [currentDifficulty, setCurrentDifficulty] = useState("medium");
    const [questionNumber, setQuestionNumber] = useState(0);
    const [topicsCovered, setTopicsCovered] = useState([]);
    const [errorMessage, setErrorMessage] = useState("");

    // ── Recording / STT state ──
    const [isRecording, setIsRecording] = useState(false);
    const [transcription, setTranscription] = useState("");
    const [liveTranscript, setLiveTranscript] = useState("");
    const [processing, setProcessing] = useState(false);
    const [timer, setTimer] = useState(0);

    // ── Webcam state ──
    const [webcamActive, setWebcamActive] = useState(false);

    // ── Cheat detection state ──
    const [tabSwitchCount, setTabSwitchCount] = useState(0);
    const [idleWarning, setIdleWarning] = useState(false);
    const tabSwitchCountRef = useRef(0);
    const maxIdleSecondsRef = useRef(0);
    const idleTimerRef = useRef(null);
    const idleStartRef = useRef(null);

    // ── Refs ──
    const speechRecRef = useRef(null);
    const liveTranscriptRef = useRef("");
    const timerRef = useRef(null);
    const videoRef = useRef(null);
    const streamRef = useRef(null);

    // ── Join interview + cheat detection on mount ──
    useEffect(() => {
        joinInterview();

        // ── Cheat Detection: Tab switch ──
        const handleVisibilityChange = () => {
            if (document.hidden) {
                tabSwitchCountRef.current += 1;
                setTabSwitchCount(tabSwitchCountRef.current);
                console.warn(`[Cheat] Tab switched (total: ${tabSwitchCountRef.current})`);
            }
        };
        document.addEventListener("visibilitychange", handleVisibilityChange);

        // ── Cheat Detection: Idle timer ──
        const IDLE_THRESHOLD_MS = 3 * 60 * 1000;  // 3 minutes
        const resetIdle = () => {
            if (idleStartRef.current) {
                const idleSecs = Math.round((Date.now() - idleStartRef.current) / 1000);
                if (idleSecs > maxIdleSecondsRef.current) {
                    maxIdleSecondsRef.current = idleSecs;
                }
            }
            setIdleWarning(false);
            idleStartRef.current = null;
            if (idleTimerRef.current) clearTimeout(idleTimerRef.current);
            idleTimerRef.current = setTimeout(() => {
                idleStartRef.current = Date.now();
                setIdleWarning(true);
            }, IDLE_THRESHOLD_MS);
        };
        window.addEventListener("mousemove", resetIdle);
        window.addEventListener("keydown", resetIdle);
        resetIdle();

        return () => {
            stopWebcam();
            if (timerRef.current) clearInterval(timerRef.current);
            if (speechRecRef.current) {
                speechRecRef.current.onend = null;
                speechRecRef.current.stop();
            }
            document.removeEventListener("visibilitychange", handleVisibilityChange);
            window.removeEventListener("mousemove", resetIdle);
            window.removeEventListener("keydown", resetIdle);
            if (idleTimerRef.current) clearTimeout(idleTimerRef.current);
        };
    }, [token]);

    const joinInterview = async () => {
        try {
            // Use non-authenticated fetch for public route
            // Strip trailing slash from baseURL to avoid "//api/..." protocol-relative URLs
            const base = api.defaults.baseURL.replace(/\/+$/, '');
            const res = await fetch(`${base}/api/interviews/join/${token}`);
            const data = await res.json();

            if (res.status === 410) {
                setStatus("expired");
                setErrorMessage(data.message);
                return;
            }
            if (res.status === 404) {
                setStatus("error");
                setErrorMessage(data.message || "Invalid interview link.");
                return;
            }
            if (!res.ok) {
                setStatus("error");
                setErrorMessage(data.message || "Failed to join interview.");
                return;
            }

            setInterviewId(data.interview_id);
            setCandidateName(data.candidate_name || "Candidate");
            setCurrentQuestion(data.question);
            setCurrentTopic(data.topic);
            setQuestionNumber(data.question_number || 1);
            setTopicsCovered(data.topics_covered || []);
            setStatus("in_progress");

            // Start webcam
            startWebcam();
        } catch (err) {
            setStatus("error");
            setErrorMessage("Could not connect to the interview server. Please try again.");
        }
    };

    // ── Webcam ──
    const startWebcam = async () => {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
            streamRef.current = stream;
            if (videoRef.current) {
                videoRef.current.srcObject = stream;
            }
            setWebcamActive(true);
        } catch (err) {
            console.error("Webcam access denied:", err);
        }
    };

    const stopWebcam = () => {
        if (streamRef.current) {
            streamRef.current.getTracks().forEach((t) => t.stop());
            streamRef.current = null;
        }
        setWebcamActive(false);
    };

    // ── Speech Recognition ──
    const startRecording = () => {
        if (isRecording) return;

        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            alert("Your browser does not support Speech Recognition. Please use Google Chrome or Microsoft Edge.");
            return;
        }

        setTranscription("");
        setLiveTranscript("");
        liveTranscriptRef.current = "";

        const recognition = new SpeechRecognition();
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.lang = "en-US";

        recognition.onresult = (event) => {
            let interim = "";
            let final = "";
            for (let i = 0; i < event.results.length; i++) {
                const transcript = event.results[i][0].transcript;
                if (event.results[i].isFinal) {
                    final += transcript + " ";
                } else {
                    interim += transcript;
                }
            }
            liveTranscriptRef.current = final;
            setLiveTranscript(final + interim);
        };

        recognition.onerror = (event) => {
            console.error("Speech recognition error:", event.error);
            if (event.error !== "no-speech") {
                stopRecording();
            }
        };

        recognition.onend = () => {
            // Auto-restart if still recording
            if (speechRecRef.current) {
                try { speechRecRef.current.start(); } catch { }
            }
        };

        try {
            recognition.start();
            speechRecRef.current = recognition;
            setIsRecording(true);

            // Start timer
            setTimer(0);
            timerRef.current = setInterval(() => setTimer((t) => t + 1), 1000);
        } catch (err) {
            console.error("Failed to start speech recognition:", err);
        }
    };

    const stopRecording = () => {
        if (speechRecRef.current) {
            speechRecRef.current.onend = null;
            speechRecRef.current.stop();
            speechRecRef.current = null;
        }

        if (timerRef.current) {
            clearInterval(timerRef.current);
            timerRef.current = null;
        }

        setIsRecording(false);

        const finalText = liveTranscriptRef.current.trim();
        if (finalText) {
            setTranscription(finalText);
            processAnswer(finalText);
        } else if (liveTranscript.trim()) {
            setTranscription(liveTranscript.trim());
            processAnswer(liveTranscript.trim());
        } else {
            setTranscription("(No speech detected)");
        }
    };

    const processAnswer = async (answerText) => {
        setProcessing(true);
        try {
            const base = api.defaults.baseURL.replace(/\/+$/, '');
            const res = await fetch(`${base}/api/interviews/candidate/${interviewId}/next`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    transcription: answerText,
                    cheat_flags: {
                        tab_switches: tabSwitchCountRef.current,
                        max_idle_seconds: maxIdleSecondsRef.current,
                    },
                }),
            });
            const data = await res.json();

            if (data.should_end) {
                setStatus("completed");
                setCurrentQuestion("");
            } else {
                setCurrentQuestion(data.question);
                setCurrentTopic(data.topic);
                setCurrentDifficulty(data.difficulty || "medium");
                setQuestionNumber(data.question_number);
                setTopicsCovered(data.topics_covered || []);
                setTranscription("");
                setLiveTranscript("");
            }
        } catch (err) {
            console.error("Failed to get next question:", err);
            setErrorMessage("Connection error. Please try again.");
        } finally {
            setProcessing(false);
        }
    };

    const formatTime = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

    // ═════════════════════════════════
    //  RENDER
    // ═════════════════════════════════

    // ── Loading ──
    if (status === "loading") {
        return (
            <div className="dash-root" style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <div style={{ textAlign: "center" }}>
                    <div className="dash-spinner" style={{ margin: "0 auto 1rem" }} />
                    <h2 style={{ color: "#fff" }}>Joining Interview...</h2>
                    <p style={{ color: "rgba(255,255,255,0.5)" }}>Please wait while we set up your session.</p>
                </div>
            </div>
        );
    }

    // ── Expired ──
    if (status === "expired") {
        return (
            <div className="dash-root" style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <div style={{
                    background: "rgba(30,30,50,0.95)", borderRadius: "16px", padding: "3rem",
                    maxWidth: "500px", textAlign: "center", border: "1px solid rgba(255,255,255,0.1)"
                }}>
                    <div style={{ fontSize: "3rem", marginBottom: "1rem" }}>⏰</div>
                    <h2 style={{ color: "#ff6b6b", marginBottom: "0.5rem" }}>Interview Link Expired</h2>
                    <p style={{ color: "rgba(255,255,255,0.6)", lineHeight: 1.6 }}>
                        {errorMessage || "This interview link has expired. Please contact the recruiter for a new invitation."}
                    </p>
                </div>
            </div>
        );
    }

    // ── Error ──
    if (status === "error") {
        return (
            <div className="dash-root" style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <div style={{
                    background: "rgba(30,30,50,0.95)", borderRadius: "16px", padding: "3rem",
                    maxWidth: "500px", textAlign: "center", border: "1px solid rgba(255,255,255,0.1)"
                }}>
                    <div style={{ fontSize: "3rem", marginBottom: "1rem" }}>❌</div>
                    <h2 style={{ color: "#ff6b6b", marginBottom: "0.5rem" }}>Unable to Join</h2>
                    <p style={{ color: "rgba(255,255,255,0.6)", lineHeight: 1.6 }}>
                        {errorMessage || "Invalid interview link."}
                    </p>
                </div>
            </div>
        );
    }

    // ── Completed ──
    if (status === "completed") {
        return (
            <div className="dash-root" style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <div style={{
                    background: "rgba(30,30,50,0.95)", borderRadius: "16px", padding: "3rem",
                    maxWidth: "500px", textAlign: "center", border: "1px solid rgba(255,255,255,0.1)"
                }}>
                    <div style={{ fontSize: "3rem", marginBottom: "1rem" }}>🎉</div>
                    <h2 style={{ color: "#4ecdc4", marginBottom: "0.5rem" }}>Interview Completed!</h2>
                    <p style={{ color: "rgba(255,255,255,0.6)", lineHeight: 1.6 }}>
                        Thank you, <strong>{candidateName}</strong>! Your interview has been recorded and will be reviewed by the recruiter.
                        You may close this window now.
                    </p>
                    <div style={{ marginTop: "1.5rem" }}>
                        <span style={{
                            background: "rgba(78, 205, 196, 0.15)", color: "#4ecdc4",
                            padding: "0.4rem 1rem", borderRadius: "20px", fontSize: "0.85rem"
                        }}>
                            {topicsCovered.length} topics covered • {questionNumber - 1} questions answered
                        </span>
                    </div>
                </div>
            </div>
        );
    }

    // ── In Progress — Main Interview ──
    return (
        <div className="dash-root" style={{ minHeight: "100vh" }}>
            {/* Nav */}
            <nav className="dash-nav">
                <div className="dash-nav-left">
                    <div className="dash-nav-logo">
                        <div className="dash-nav-logo-icon">Ai</div>
                        <span className="dash-nav-logo-text">AiCruiter Interview</span>
                    </div>
                </div>
                <div className="dash-nav-right">
                    <span style={{
                        background: "rgba(78, 205, 196, 0.15)", color: "#4ecdc4",
                        padding: "0.3rem 0.8rem", borderRadius: "12px", fontSize: "0.8rem"
                    }}>
                        Question {questionNumber} • {currentTopic?.replace(/_/g, " ")}
                    </span>
                    {/* Difficulty badge */}
                    <span style={{
                        background: currentDifficulty === "hard" ? "rgba(255,77,77,0.15)" :
                                    currentDifficulty === "easy" ? "rgba(46,213,115,0.15)" :
                                    "rgba(255,165,0,0.15)",
                        color: currentDifficulty === "hard" ? "#ff4d4d" :
                               currentDifficulty === "easy" ? "#2ed573" : "#ffa500",
                        padding: "0.3rem 0.8rem", borderRadius: "12px", fontSize: "0.8rem",
                        textTransform: "capitalize", fontWeight: 600,
                    }}>
                        {currentDifficulty === "hard" ? "⬆" : currentDifficulty === "easy" ? "⬇" : "→"} {currentDifficulty}
                    </span>
                    <div className="dash-user-badge">👤 {candidateName}</div>
                </div>
            </nav>

            {/* Cheat Detection Banners */}
            {tabSwitchCount > 0 && (
                <div style={{
                    background: "rgba(255,77,77,0.15)", border: "1px solid rgba(255,77,77,0.4)",
                    color: "#ff4d4d", padding: "0.5rem 1.5rem", textAlign: "center",
                    fontSize: "0.85rem", fontWeight: 500,
                }}>
                    ⚠ Tab switch detected ({tabSwitchCount}x) — this will be reported to the recruiter
                </div>
            )}
            {idleWarning && (
                <div style={{
                    background: "rgba(255,165,0,0.12)", border: "1px solid rgba(255,165,0,0.3)",
                    color: "#ffa500", padding: "0.5rem 1.5rem", textAlign: "center",
                    fontSize: "0.85rem", fontWeight: 500,
                }}>
                    ⏱ No activity detected for 3 minutes — are you still there?
                </div>
            )}

            <div className="dash-container" style={{ paddingTop: "2rem" }}>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1.5rem", marginBottom: "1.5rem" }}>
                    {/* ── Webcam ── */}
                    <div style={{
                        background: "rgba(255,255,255,0.03)", borderRadius: "16px",
                        border: "1px solid rgba(255,255,255,0.08)", overflow: "hidden",
                        aspectRatio: "16/9", position: "relative",
                    }}>
                        <video
                            ref={videoRef}
                            autoPlay
                            muted
                            playsInline
                            style={{ width: "100%", height: "100%", objectFit: "cover", transform: "scaleX(-1)" }}
                        />
                        {!webcamActive && (
                            <div style={{
                                position: "absolute", inset: 0, display: "flex", alignItems: "center",
                                justifyContent: "center", color: "rgba(255,255,255,0.3)", fontSize: "1rem"
                            }}>
                                📷 Webcam initializing...
                            </div>
                        )}
                        {isRecording && (
                            <div style={{
                                position: "absolute", top: 12, right: 12,
                                background: "rgba(255,59,48,0.9)", color: "#fff",
                                padding: "0.2rem 0.6rem", borderRadius: "8px",
                                fontSize: "0.75rem", fontWeight: 600,
                                animation: "pulse 1s infinite",
                            }}>
                                🔴 REC {formatTime(timer)}
                            </div>
                        )}
                    </div>

                    {/* ── Question Panel ── */}
                    <div style={{
                        background: "rgba(255,255,255,0.03)", borderRadius: "16px",
                        border: "1px solid rgba(255,255,255,0.08)", padding: "1.5rem",
                        display: "flex", flexDirection: "column", justifyContent: "space-between",
                    }}>
                        <div>
                            <div style={{
                                display: "flex", justifyContent: "space-between", alignItems: "center",
                                marginBottom: "1rem"
                            }}>
                                <span style={{ color: "rgba(255,255,255,0.4)", fontSize: "0.8rem" }}>
                                    AI Interviewer
                                </span>
                                <span style={{
                                    background: "rgba(123, 92, 255, 0.15)", color: "#a78bfa",
                                    padding: "0.2rem 0.6rem", borderRadius: "8px", fontSize: "0.7rem"
                                }}>
                                    {currentTopic?.replace(/_/g, " ")}
                                </span>
                            </div>
                            <p style={{
                                fontSize: "1.05rem", color: "#fff", lineHeight: 1.7,
                                fontWeight: 400,
                            }}>
                                {processing ? "Generating next question..." : currentQuestion}
                            </p>
                        </div>

                        {/* Topic progress */}
                        <div style={{ marginTop: "1rem" }}>
                            <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                                {["technical_skills", "problem_solving", "system_design", "behavioral", "situational", "communication"].map((t) => (
                                    <span
                                        key={t}
                                        style={{
                                            fontSize: "0.65rem", padding: "0.15rem 0.5rem", borderRadius: "6px",
                                            background: topicsCovered.includes(t) ? "rgba(78, 205, 196, 0.15)" : "rgba(255,255,255,0.05)",
                                            color: topicsCovered.includes(t) ? "#4ecdc4" : "rgba(255,255,255,0.3)",
                                        }}
                                    >
                                        {topicsCovered.includes(t) ? "✓ " : ""}{t.replace(/_/g, " ")}
                                    </span>
                                ))}
                            </div>
                        </div>
                    </div>
                </div>

                {/* ── Transcription & Controls ── */}
                <div style={{
                    background: "rgba(255,255,255,0.03)", borderRadius: "16px",
                    border: "1px solid rgba(255,255,255,0.08)", padding: "1.5rem",
                }}>
                    {/* Live transcript preview */}
                    {(isRecording || liveTranscript) && (
                        <div style={{
                            background: "rgba(255,255,255,0.03)", borderRadius: "8px",
                            padding: "0.8rem 1rem", marginBottom: "1rem", minHeight: "3rem",
                            border: isRecording ? "1px solid rgba(123, 92, 255, 0.3)" : "1px solid rgba(255,255,255,0.05)",
                        }}>
                            <p style={{ color: "rgba(255,255,255,0.5)", fontSize: "0.75rem", marginBottom: "0.3rem" }}>
                                {isRecording ? "🎙 Listening..." : "📝 Your answer:"}
                            </p>
                            <p style={{ color: "#fff", fontSize: "0.9rem", lineHeight: 1.5 }}>
                                {liveTranscript || transcription || "Start speaking..."}
                            </p>
                        </div>
                    )}

                    {/* Controls */}
                    <div style={{ display: "flex", gap: "0.75rem", justifyContent: "center" }}>
                        {!isRecording ? (
                            <button
                                className="dash-btn-primary"
                                onClick={startRecording}
                                disabled={processing}
                                style={{
                                    padding: "0.75rem 2rem", fontSize: "1rem",
                                    borderRadius: "12px",
                                    background: processing ? "rgba(255,255,255,0.1)" : undefined,
                                }}
                            >
                                {processing ? (
                                    <><div className="dash-spinner" style={{ width: 18, height: 18, borderWidth: 2 }} /> Processing...</>
                                ) : (
                                    "🎙 Start Recording"
                                )}
                            </button>
                        ) : (
                            <button
                                onClick={stopRecording}
                                style={{
                                    padding: "0.75rem 2rem", fontSize: "1rem",
                                    borderRadius: "12px", border: "2px solid #ff6b6b",
                                    background: "rgba(255,107,107,0.15)", color: "#ff6b6b",
                                    cursor: "pointer", fontWeight: 600,
                                }}
                            >
                                ⏹ Stop Recording ({formatTime(timer)})
                            </button>
                        )}
                    </div>
                </div>
            </div>

            <style>{`
                @keyframes pulse {
                    0%, 100% { opacity: 1; }
                    50% { opacity: 0.5; }
                }
            `}</style>
        </div>
    );
}
