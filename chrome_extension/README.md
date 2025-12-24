# Plan And Pantry Recipe Saver Chrome Extension v2.0

A simplified Chrome extension that saves recipes from any webpage to your Plan And Pantry account using Google login and backend processing.

## ✨ Features

- 🔐 **Google Sign-In**: Secure authentication using your Google account
- 🍽️ **Smart Recipe Detection**: AI-powered extraction from any recipe webpage
- 📱 **Instagram Support**: Works with Instagram recipe posts and stories  
- ⚡ **Instant Save**: One-click recipe saving to your favorites
- 🎯 **Zero Configuration**: No API keys or setup required
- 🔄 **Backend Processing**: Leverages your existing Plan And Pantry infrastructure

## 🚀 Installation

### 1. Setup Backend Domain
Edit `popup.js` and update the backend URL:
```javascript
const CONFIG = {
    BACKEND_URL: 'https://your-deployed-app.com', // Change this to your backend
    OAUTH_CLIENT_ID: 'YOUR_GOOGLE_CLIENT_ID.apps.googleusercontent.com'
};
```

### 2. Configure OAuth Client ID
Update `manifest.json` with your Google OAuth client ID:
```json
{
  "oauth2": {
    "client_id": "YOUR_GOOGLE_CLIENT_ID.apps.googleusercontent.com",
    "scopes": ["openid", "email", "profile"]
  }
}
```

### 3. Install Extension
1. Open Chrome and go to `chrome://extensions/`
2. Enable "Developer mode" (toggle in top right)
3. Click "Load unpacked"
4. Select the `chrome_extension` folder

## 📱 Usage

### First Time Setup
1. **Click Extension Icon** in Chrome toolbar
2. **Sign in with Google** using your Plan And Pantry account
3. Extension remembers your login

### Saving Recipes
1. **Navigate to any recipe page** (works on recipe sites, blogs, Instagram)
2. **Click extension icon**  
3. **Click "Save Recipe from This Page"**
4. **Done!** Recipe appears in your Plan And Pantry favorites

### Supported Sites
- ✅ AllRecipes, Food Network, Bon Appétit
- ✅ Food blogs and cooking websites
- ✅ Instagram recipe posts and reels
- ✅ Pinterest recipe pins
- ✅ Any website with recipe content

## 🏗️ Architecture

### Simple Flow
```
Recipe Page → Extension → Google Auth → Backend API → AI Processing → Firebase Save
```

### Components
- **Content Script**: Extracts page content intelligently
- **Popup Interface**: Handles authentication and user interaction
- **Backend Integration**: Sends content to your existing Flask app
- **AI Processing**: Uses your Gemini integration for recipe parsing
- **Firebase Storage**: Saves to your existing database

### Authentication
- Uses Chrome's identity API for Google OAuth
- Stores auth tokens securely in Chrome storage
- Sends tokens to backend for session authentication
- No API keys stored in extension

## 🔧 Backend Requirements

Your Flask app needs these new endpoints (already implemented):

### `/api/extract-recipe` (POST)
```python
@app.route('/api/extract-recipe', methods=['POST', 'OPTIONS'])
@allowed_user_required
def api_extract_recipe():
    # Accepts: {url, title, content, domain}
    # Returns: {success: true, recipe: {...}}
```

### `/api/user-info` (GET)  
```python
@app.route('/api/user-info', methods=['GET'])
@allowed_user_required
def api_user_info():
    # Returns: {id, name, email, picture}
```

### CORS Headers
```python
response.headers.add('Access-Control-Allow-Origin', 'chrome-extension://*')
response.headers.add('Access-Control-Allow-Credentials', 'true')
```

## 🔍 How It Works

### Content Extraction
1. **Structured Data**: Checks for JSON-LD recipe schema
2. **Meta Tags**: Extracts Open Graph and recipe metadata  
3. **Content Analysis**: Intelligently selects main recipe content
4. **Text Cleanup**: Removes ads, navigation, and irrelevant content

### AI Processing
1. **Backend Receives**: URL, title, content, and domain
2. **LLM Analysis**: Uses your existing Gemini integration
3. **Recipe Parsing**: Extracts name, ingredients, instructions, category
4. **Automatic Save**: Adds directly to your Firebase favorites

### Error Handling
- Graceful fallback when content extraction fails
- Clear error messages for users
- Duplicate detection (prevents saving same recipe twice)
- Network error recovery

## 🔐 Security & Privacy

- ✅ **No API Keys**: All sensitive credentials stay on your backend
- ✅ **Secure Auth**: Uses Google's official Chrome identity API
- ✅ **Local Storage**: Only auth tokens stored locally in Chrome
- ✅ **HTTPS Only**: All communication over secure connections
- ✅ **No External Servers**: Direct communication with your backend

## 🐛 Troubleshooting

### Common Issues

**"Sign in failed"**
- Check that OAuth client ID is correctly set in manifest.json
- Verify the client ID matches your Google Console configuration
- Ensure backend CORS headers are properly configured

**"Failed to extract recipe"**
- Try a different recipe website
- Check that the page contains actual recipe content
- Some heavily dynamic sites may not work well

**"Connection failed"**
- Verify backend URL is correct in popup.js
- Check that your backend server is running
- Ensure CORS is properly configured for chrome-extension://*

### Development Tips
- Check browser console for detailed error messages
- Test with simple recipe sites first (like AllRecipes)
- Verify backend endpoints work with curl/Postman

## 🔄 Differences from v1.0

### v1.0 (Complex)
- Required manual API key configuration
- Firebase setup in extension
- Direct LLM calls from browser
- Complex configuration UI

### v2.0 (Simplified)  
- Google login only
- Backend handles all processing
- Zero configuration required
- One-click recipe saving

## 📊 Benefits of Backend Integration

- **Consistency**: Same LLM logic as web app
- **Security**: API keys protected on server
- **Reliability**: Better error handling and rate limiting
- **Maintainability**: Single codebase for recipe parsing
- **Scalability**: Can add caching, analytics, etc.

## 🔧 Development

### File Structure
```
chrome_extension/
├── manifest.json          # Extension config with OAuth
├── popup.html             # Simplified UI
├── popup.js              # Auth + backend integration  
├── content.js            # Page content extraction
├── background.js         # Service worker
└── README.md             # This file
```

### Testing Locally
1. Set `BACKEND_URL` to `http://localhost:8080`
2. Start your Flask development server
3. Load extension in Chrome developer mode
4. Test with various recipe websites

This architecture provides the best of both worlds: the convenience of a Chrome extension with the power and security of your existing backend infrastructure! 🎉