import axios from 'axios';

// Create axios instance with base URL
// In development, requests are proxied through Vite (see vite.config.js)
// In production, set VITE_API_URL to the backend URL
const api = axios.create({
    baseURL: import.meta.env.VITE_API_URL || '/',
    headers: {
        'Content-Type': 'application/json'
    }
});

// Request interceptor for adding auth token
api.interceptors.request.use(
    (config) => {
        const token = localStorage.getItem('token');
        if (token) {
            config.headers.Authorization = `Bearer ${token}`;
        }
        return config;
    },
    (error) => {
        return Promise.reject(error);
    }
);

// Response interceptor for handling errors
api.interceptors.response.use(
    (response) => response,
    (error) => {
        if (error.response?.status === 401) {
            // Don't redirect if this is a login/register attempt — let the
            // AuthContext catch handler show the error message instead
            const url = error.config?.url || '';
            const isAuthRequest = url.includes('/login') || url.includes('/register');
            if (!isAuthRequest) {
                localStorage.removeItem('token');
                localStorage.removeItem('user');
                window.location.href = '/login';
            }
        }
        return Promise.reject(error);
    }
);

export default api;

