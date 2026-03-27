import React, { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import api from "../config/axios";
import "./Auth.css";

/**
 * Email Verification Page.
 * Accessed via /verify-email/:token (public, no login required).
 * Calls the backend to verify the user's email address.
 */
const VerifyEmailPage = () => {
    const { token } = useParams();
    const [status, setStatus] = useState("verifying"); // verifying | success | already | error
    const [message, setMessage] = useState("");

    useEffect(() => {
        verifyEmail();
    }, [token]);

    const verifyEmail = async () => {
        try {
            const res = await api.get(`/api/auth/verify/${token}`);
            if (res.data.verified) {
                setStatus(res.data.message?.includes("already") ? "already" : "success");
            } else {
                setStatus("error");
            }
            setMessage(res.data.message);
        } catch (err) {
            setStatus("error");
            setMessage(err.response?.data?.message || "Verification failed. The link may be invalid or expired.");
        }
    };

    return (
        <div className="auth-container">
            <div className="auth-card" style={{ textAlign: "center" }}>
                <div className="auth-header">
                    <div className="auth-icon" style={{
                        background: status === "error"
                            ? "rgba(255,107,107,0.15)"
                            : "rgba(78,205,196,0.15)",
                        color: status === "error" ? "#ff6b6b" : "#4ecdc4",
                        fontSize: "2rem",
                        width: 60,
                        height: 60,
                        borderRadius: "50%",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        margin: "0 auto",
                    }}>
                        {status === "verifying" && "⏳"}
                        {status === "success" && "✅"}
                        {status === "already" && "✅"}
                        {status === "error" && "❌"}
                    </div>

                    <h1 style={{ marginTop: "1rem" }}>
                        {status === "verifying" && "Verifying Your Email..."}
                        {status === "success" && "Email Verified!"}
                        {status === "already" && "Already Verified"}
                        {status === "error" && "Verification Failed"}
                    </h1>

                    <p style={{ color: "var(--text-secondary)", lineHeight: 1.6, marginTop: "0.5rem" }}>
                        {status === "verifying"
                            ? "Please wait while we verify your email address..."
                            : message}
                    </p>
                </div>

                {(status === "success" || status === "already") && (
                    <Link to="/login" className="auth-button" style={{
                        display: "inline-block",
                        marginTop: "1.5rem",
                        textDecoration: "none",
                        textAlign: "center",
                    }}>
                        Continue to Login
                    </Link>
                )}

                {status === "error" && (
                    <div style={{ marginTop: "1.5rem" }}>
                        <Link to="/signup" className="auth-button" style={{
                            display: "inline-block",
                            textDecoration: "none",
                            textAlign: "center",
                        }}>
                            Back to Sign Up
                        </Link>
                    </div>
                )}
            </div>
        </div>
    );
};

export default VerifyEmailPage;
