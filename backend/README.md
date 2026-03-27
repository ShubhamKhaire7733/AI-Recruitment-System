# AiCruiter Backend

Modular Flask backend for SmartHire application with authentication and routing.

## Project Structure

```
backend/
├── __init__.py
├── app.py                 # Main Flask application
├── config.py              # Configuration settings
├── database.py            # MongoDB connection
├── requirements.txt       # Python dependencies
├── .env.example          # Environment variables template
├── middleware/
│   ├── __init__.py
│   └── auth.py           # Authentication middleware and JWT utilities
└── routes/
    ├── __init__.py
    └── auth.py           # Authentication routes (login, register, profile)
```

## Setup Instructions

### 1. Create Virtual Environment

```bash
python -m venv venv
```

### 2. Activate Virtual Environment

**Windows (Command Prompt):**
```bash
venv\Scripts\activate
```

**Windows (PowerShell):**
```bash
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the `backend/` directory based on `.env.example`:

```env
FLASK_ENV=development
SECRET_KEY=your-secret-key-here
MONGODB_URI=mongodb://localhost:27017/
DATABASE_NAME=smarthire
JWT_SECRET_KEY=your-jwt-secret-key-here
JWT_EXPIRATION_HOURS=24
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
HOST=0.0.0.0
PORT=5000
```

### 5. Configure MongoDB Connection

**For Local MongoDB:**
- Ensure MongoDB is running on your system
- Default connection: `mongodb://localhost:27017/`
- Set `MONGODB_URI=mongodb://localhost:27017/` in your `.env` file

**For MongoDB Atlas (Cloud):**
1. Get your connection string from MongoDB Atlas dashboard
2. It should look like: `mongodb+srv://username:password@cluster.mongodb.net/?appName=SmartHire`
3. **IMPORTANT**: Replace `username` and `password` with your actual credentials
   - **DO NOT** use placeholder values like `<password>` or `<beproject>`
   - If your password contains special characters (like `@`, `#`, `%`), use them as-is in the URI - PyMongo handles encoding automatically
4. Ensure your IP address is whitelisted in MongoDB Atlas Network Access
5. Set `MONGODB_URI` in your `.env` file with the complete connection string

**Example `.env` for Atlas:**
```env
MONGODB_URI=mongodb+srv://beproject:your_actual_password_here@smarthire.lggtyrr.mongodb.net/?appName=SmartHire
DATABASE_NAME=smarthire
```

**Common Issues:**
- ❌ **"bad auth : authentication failed"** → Check username/password are correct (no placeholders)
- ❌ **"IP not whitelisted"** → Add your IP address in MongoDB Atlas Network Access settings
- ❌ **"connection timeout"** → Check network connectivity and firewall settings

### 6. Run the Application

```bash
python app.py
```

The server will start on `http://localhost:5000`

## API Endpoints

### Authentication

- **POST** `/api/register` - Register a new user
  - Body: `{ "name": "string", "email": "string", "password": "string" }`
  - Returns: User object

- **POST** `/api/login` - User login
  - Body: `{ "email": "string", "password": "string" }`
  - Returns: `{ "token": "string", "user": {...} }`

- **GET** `/api/me` - Get current user (Protected)
  - Headers: `Authorization: Bearer <token>`
  - Returns: User object

- **PUT** `/api/profile` - Update user profile (Protected)
  - Headers: `Authorization: Bearer <token>`
  - Body: `{ "name": "string" }`
  - Returns: Updated user object

### Health Check

- **GET** `/api/health` - Health check endpoint
  - Returns: Server and database status

## Authentication

The API uses JWT (JSON Web Tokens) for authentication. After successful login, include the token in the Authorization header:

```
Authorization: Bearer <your-token>
```

## Modules

### Config (`config.py`)
- Centralized configuration management
- Environment variable handling
- Different config classes for development/production

### Database (`database.py`)
- MongoDB connection management
- Singleton pattern for database instance
- Connection error handling

### Auth Middleware (`middleware/auth.py`)
- JWT token generation and validation
- `@token_required` decorator for protected routes
- Token expiration handling

### Auth Routes (`routes/auth.py`)
- User registration
- User login
- Get current user
- Update user profile
- All routes properly validated and error-handled

## Error Handling

All endpoints return consistent JSON error responses:

```json
{
  "message": "Error message here"
}
```

HTTP Status Codes:
- `200` - Success
- `201` - Created
- `400` - Bad Request
- `401` - Unauthorized
- `404` - Not Found
- `500` - Internal Server Error
- `503` - Service Unavailable (database connection failed)

## Development

The application uses Flask's development server by default. For production, use a production WSGI server like Gunicorn or uWSGI.

