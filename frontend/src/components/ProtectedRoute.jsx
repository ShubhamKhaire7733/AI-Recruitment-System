import React from 'react';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';

const ProtectedRoute = ({ children }) => {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div style={{
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        minHeight: '100vh'
      }}>
        <div>Loading...</div>
      </div>
    );
  }

  // Check both React state AND localStorage to handle the race condition
  // where navigate fires before setUser re-render propagates
  const token = localStorage.getItem('token');
  const isAuthenticated = user || token;

  return isAuthenticated ? children : <Navigate to="/login" replace />;
};

export default ProtectedRoute;

