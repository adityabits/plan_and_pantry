# Plan And Pantry 🍳

An AI-powered meal planning web application that helps you manage recipes, track pantry items, and discover new recipes using intelligent search.

## ✨ Features

- 🤖 **AI Meal Planning** - Powered by Google Gemini Flash 3
- 📚 **Recipe Management** - Save and organize your favorite recipes with categories
- 🥕 **Pantry Tracking** - Keep track of ingredients you have on hand
- 🔍 **Recipe Search** - Find new recipes from the web using Tavily API
- 🎤 **Voice Input** - Dictate your requests using speech-to-text
- 🔗 **URL Parsing** - Add recipes directly from recipe websites and Instagram
- 🌐 **Chrome Extension** - Save recipes while browsing
- 🔐 **Google OAuth** - Secure authentication
- 💾 **Firebase Storage** - Cloud-based data persistence
- 🐳 **Docker Ready** - Easy deployment with Docker

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Docker (optional, for containerized deployment)
- Google Cloud account (for OAuth and Firebase)
- Gemini API key
- Tavily API key

### 1. Clone the Repository

```bash
git clone https://github.com/adityabits/plan_and_pantry.git
cd plan_and_pantry
```

### 2. Set Up Environment Variables

Copy the example environment file:

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```bash
# Gemini API Key (get from https://makersuite.google.com/app/apikey)
GEMINI_API_KEY=your_gemini_api_key_here

# Tavily API Key (get from https://tavily.com)
TAVILY_API_KEY=your_tavily_api_key_here

# Google OAuth (from Google Cloud Console)
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-client-secret

# Firebase credentials (base64 encoded)
FIREBASE_CREDENTIALS_JSON=base64_encoded_json_here

# Flask configuration
SECRET_KEY=your-secret-key-here
```

### 3. Set Up Firebase

1. Go to [Firebase Console](https://console.firebase.google.com/)
2. Create a new project
3. Enable **Realtime Database**
4. Go to Project Settings → Service Accounts
5. Generate a new private key (download JSON)
6. Encode the JSON file:
   ```bash
   base64 -i your-firebase-key.json
   ```
7. Add the base64 string to `FIREBASE_CREDENTIALS_JSON` in `.env`

### 4. Set Up Google OAuth

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select existing
3. Enable Google+ API
4. Go to Credentials → Create Credentials → OAuth 2.0 Client ID
5. Application type: Web application
6. Authorized redirect URIs:
   - `http://localhost:8080/callback` (for local dev)
   - Your production URL + `/callback`
7. Copy Client ID and Client Secret to `.env`

### 5. Run the Application

#### Option A: Docker (Recommended)

```bash
# Quick restart (uses cache)
./restart.sh

# Full rebuild
./rebuild.sh
```

Access at: http://localhost:8080

#### Option B: Local Python

```bash
# Install dependencies
pip install -r requirements.txt

# Run the app
python app.py
```

Access at: http://localhost:8080

## 📖 Usage

### Chat Interface

Ask the AI assistant to:
- "What should I cook this week?"
- "I have chicken and rice in my fridge"
- "Search for easy pasta recipes"
- "Add spaghetti carbonara to my favorites"
- "I'm out of milk and eggs"

### Managing Data

Click the menu (☰) to:
- **View Favorites** - See all your saved recipes organized by category
- **View Ingredients** - Check your pantry inventory
- **View Preferences** - Manage dietary restrictions and preferences
- **Clear Chat** - Start a fresh conversation

### Voice Input

Click the microphone button (🎤) to:
1. Record your message
2. Automatically transcribe and send
3. Get AI response

### Adding Recipes

Three ways to add recipes:

1. **Natural Language**: "Add chicken tikka masala to my favorites"
2. **From URL**: "Add to favorites https://www.allrecipes.com/recipe/123"
3. **Manual Form**: Click "+ Add Recipe" in the Favorites modal

### Chrome Extension

Save recipes while browsing:
1. Install the extension from `chrome_extension/`
2. Navigate to a recipe page
3. Click the extension icon
4. Recipe is automatically saved to your favorites

## 🛠️ Development

### Project Structure

```
plan_and_pantry/
├── app.py                 # Main Flask application
├── firebase_service.py    # Firebase integration
├── url_parser.py          # Recipe URL parsing
├── templates/             # HTML templates
│   └── index.html        # Main chat interface
├── static/               # CSS, images
├── chrome_extension/     # Browser extension
├── Dockerfile            # Docker configuration
├── docker-compose.yml    # Docker Compose setup
├── requirements.txt      # Python dependencies
├── restart.sh            # Quick Docker restart
└── rebuild.sh            # Full Docker rebuild

```

### Available Scripts

- `./restart.sh` - Quick restart with Docker cache (~10-30s)
- `./rebuild.sh` - Full rebuild without cache (~2-3min)
- `./deploy.sh` - Deploy to Google Cloud Run

### Docker Commands

```bash
# View logs
docker-compose logs -f meal-planner

# Stop containers
docker-compose down

# Restart without rebuild
docker-compose restart
```

## 🌐 Deployment

### Google Cloud Run

See [DEPLOYMENT.md](DEPLOYMENT.md) for detailed deployment instructions.

Quick deploy:
```bash
./deploy.sh
```

## 🔑 API Keys

### Gemini API
1. Visit [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Create an API key
3. Add to `.env` as `GEMINI_API_KEY`

### Tavily API
1. Visit [Tavily](https://tavily.com)
2. Sign up and create an API key
3. Add to `.env` as `TAVILY_API_KEY`

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📝 License

This project is open source and available under the MIT License.

## 🙏 Acknowledgments

- Powered by Google Gemini Flash 3
- Recipe search by Tavily API
- Built with Flask and Firebase
- UI enhanced with voice input capabilities

---

**Built with ❤️ and AI assistance from Claude Code**
