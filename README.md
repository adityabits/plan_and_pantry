# Meal Planner Chat App

A terminal-based AI meal planner that uses Google Gemini and integrates with Google Sheets to access your favorite recipes.

## Features

- 🤖 AI-powered meal planning using Google Gemini
- 📊 Integrates with Google Sheets to load your favorite recipes
- 💬 Interactive terminal chat interface
- 💾 Save meal plans as JSON files
- 🛒 Generate shopping lists
- 🥗 Handle dietary restrictions and preferences

## Setup Instructions

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Set up Google Gemini API

1. Go to [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Create an API key for Gemini
3. Copy the API key

### 3. Set up Google Sheets Integration

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select an existing one
3. Enable the Google Sheets API
4. Create a Service Account:
   - Go to "Credentials" → "Create Credentials" → "Service Account"
   - Download the JSON credentials file
   - Save it securely on your system

5. Share your Google Sheet with the service account:
   - Open your Google Sheet
   - Click "Share"
   - Add the service account email (found in the JSON file) with "Viewer" permissions

### 4. Configure Environment Variables

Create a `.env` file in the project directory:

```bash
cp .env.example .env
```

Edit the `.env` file with your actual values:

```
GEMINI_API_KEY=your_actual_gemini_api_key
GOOGLE_SHEETS_CREDENTIALS_PATH=/path/to/your/service-account-credentials.json
RECIPE_SHEET_ID=10cSSQa11vUPxu_fGrBkL17gn4QcYIxcvaZtrDZpzlb8
```

### 5. Prepare Your Google Sheet

Make sure your Google Sheet has a column named "Name" containing your favorite recipe names.

## Usage

### Terminal Version (Legacy)
```bash
python meal_planner.py
```

### Web Application (Recommended)
```bash
python app.py
```

Then open your browser to: `http://localhost:5000`

### Web Interface Features

- **Chat Interface**: Interactive conversation with the AI
- **Quick Prompts**: Pre-made prompts for common requests
- **View Data**: See your recipes, ingredients, and staples
- **Save Plans**: Export meal plans to JSON files
- **Responsive Design**: Works on desktop and mobile

### Quick Prompts Available

- "Plan meals for this week"
- "Create a shopping list for 3 days"  
- "Suggest vegetarian meals"
- "Plan meals using my favorite recipes"

### Terminal Commands (Legacy Version)

- `quit/exit/q` - Exit the application
- `help` - Show available commands
- `recipes` - Display your favorite recipes
- `ingredients` - Show available ingredients
- `save` - Save current conversation
- `clear` - Clear chat history
- `reload` - Reload data from Google Sheets

## Troubleshooting

- If Google Sheets integration fails, the app will run without favorite recipes
- Make sure your service account has access to the Google Sheet
- Verify your API keys are correct in the `.env` file
- Check that the "Name" column exists in your Google Sheet