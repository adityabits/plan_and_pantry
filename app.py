#!/usr/bin/env python3
"""
Plan And Pantry - AI Meal Planner
A Flask-based web application that uses Google Gemini Flash 3 to help plan meals,
manage recipes, track pantry items, and search for new recipes using Tavily API.
Stores user data in Firebase Realtime Database.
"""

import os
import json
import logging
from datetime import datetime
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
# Removed flask-session import - using Flask's built-in signed cookies
from dotenv import load_dotenv
import google.generativeai as genai
import pdb  # Python debugger
from authlib.integrations.flask_client import OAuth
from functools import wraps
from firebase_service import FirebaseService
from url_parser import parse_recipe_url, parse_recipe_from_content
from tavily import TavilyClient

# Set up logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

app = Flask(__name__)

# Production-ready configuration
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'your-secret-key-change-this')

# Use Flask's built-in signed cookies (no Flask-Session needed)
app.config['SESSION_PERMANENT'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = 86400  # 24 hours

# Security headers and settings
app.config['SESSION_COOKIE_SECURE'] = os.getenv('FLASK_ENV') == 'production'
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

# Configure OAuth only if credentials are present
google_client_id = os.getenv('GOOGLE_CLIENT_ID')
google_client_secret = os.getenv('GOOGLE_CLIENT_SECRET')

if google_client_id and google_client_secret:
    oauth = OAuth(app)
    google = oauth.register(
        name='google',
        client_id=google_client_id,
        client_secret=google_client_secret,
        authorize_url='https://accounts.google.com/o/oauth2/v2/auth',
        authorize_params=None,
        access_token_url='https://oauth2.googleapis.com/token',
        access_token_params=None,
        refresh_token_url=None,
        jwks_uri='https://www.googleapis.com/oauth2/v3/certs',
        client_kwargs={
            'scope': 'openid email profile'
        }
    )
    logger.info("OAuth configured successfully")
else:
    logger.error("Google OAuth credentials not found. Please set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables.")
    oauth = None
    google = None

def login_required(f):
    """Decorator to require authentication"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Add security headers
@app.after_request
def after_request(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    if os.getenv('FLASK_ENV') == 'production':
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response

class MealPlannerService:
    def __init__(self):
        # Configure Gemini
        api_key = os.getenv('GEMINI_API_KEY')
        if not api_key:
            raise ValueError("GEMINI_API_KEY not found in environment variables")
        
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-3-flash-preview')
        
        # Configure generation settings - increased limits for better responses
        self.generation_config = genai.types.GenerationConfig(
            temperature=0.7,  # Moderate creativity 
            max_output_tokens=4096,  # Increased token limit for richer responses
        )
        
        # Configure safety settings to be very permissive for food content
        self.safety_settings = [
            {
                "category": "HARM_CATEGORY_HARASSMENT",
                "threshold": "BLOCK_NONE"
            },
            {
                "category": "HARM_CATEGORY_HATE_SPEECH",
                "threshold": "BLOCK_NONE"
            },
            {
                "category": "HARM_CATEGORY_SEXUALLY_EXPLICIT",
                "threshold": "BLOCK_ONLY_HIGH"
            },
            {
                "category": "HARM_CATEGORY_DANGEROUS_CONTENT",
                "threshold": "BLOCK_ONLY_HIGH"
            }
        ]
        
        # Initialize Firebase service
        self.firebase = FirebaseService()

        # Initialize Tavily client for web search
        tavily_api_key = os.getenv('TAVILY_API_KEY')
        if tavily_api_key:
            self.tavily_client = TavilyClient(api_key=tavily_api_key)
            logger.info("Tavily API client initialized successfully")
        else:
            self.tavily_client = None
            logger.warning("TAVILY_API_KEY not found. Recipe web search will not be available.")

        # Define tool functions for LLM
        self.tools = [
            {
                "function_declarations": [
                    {
                        "name": "add_ingredients",
                        "description": "Add seasonal or current ingredients to the user's ingredient list",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "ingredients": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "List of ingredients to add (e.g., ['chicken breast', 'tomatoes', 'basil'])"
                                }
                            },
                            "required": ["ingredients"]
                        }
                    },
                    {
                        "name": "add_favorites",
                        "description": "Add favorite recipes to the user's favorites collection",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "favorites": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "name": {
                                                "type": "string",
                                                "description": "Name of the recipe"
                                            },
                                            "url": {
                                                "type": "string",
                                                "description": "Optional URL to the recipe (if user provides a link)"
                                            },
                                            "ingredients": {
                                                "type": "array",
                                                "items": {"type": "string"},
                                                "description": "Optional list of main ingredients for this recipe (e.g., ['chicken breast', 'tomatoes', 'basil'])"
                                            },
                                            "category": {
                                                "type": "string",
                                                "description": "Optional category for the recipe (e.g., 'dinner', 'breakfast', 'dessert', 'snack', 'salad')"
                                            }
                                        },
                                        "required": ["name"]
                                    },
                                    "description": "List of favorite recipes to add. Each recipe should have a name, optionally a URL if the user provides one, optionally a list of main ingredients, and optionally a category."
                                }
                            },
                            "required": ["favorites"]
                        }
                    },
                    {
                        "name": "add_preferences",
                        "description": "Add dietary preferences, restrictions, or cooking preferences to the user's profile",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "preferences": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "List of preferences to add (e.g., ['vegetarian', 'low sodium', 'quick meals under 30 min'])"
                                }
                            },
                            "required": ["preferences"]
                        }
                    },
                    {
                        "name": "remove_ingredients",
                        "description": "Remove ingredients from the user's ingredient list",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "ingredients": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "List of ingredient names to remove (e.g., ['chicken breast', 'tomatoes'])"
                                }
                            },
                            "required": ["ingredients"]
                        }
                    },
                    {
                        "name": "remove_favorites",
                        "description": "Remove favorite recipes from the user's favorites collection",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "favorites": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "List of recipe names to remove (e.g., ['Chicken Parmesan', 'Veggie Stir Fry'])"
                                }
                            },
                            "required": ["favorites"]
                        }
                    },
                    {
                        "name": "remove_preferences",
                        "description": "Remove dietary preferences or restrictions from the user's profile",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "preferences": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "List of preferences to remove (e.g., ['vegetarian', 'low sodium'])"
                                }
                            },
                            "required": ["preferences"]
                        }
                    },
                    {
                        "name": "parse_recipe_url",
                        "description": "Parse a URL (recipe website or Instagram post) to extract recipe information and add it to favorites. If user provided additional context about the recipe (ingredients, title, category), include it to enhance parsing.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "url": {
                                    "type": "string",
                                    "description": "The URL to parse (recipe website, blog, or Instagram post)"
                                },
                                "user_context": {
                                    "type": "string",
                                    "description": "Optional: Additional context provided by the user about the recipe (ingredients, title, category, etc.)"
                                }
                            },
                            "required": ["url"]
                        }
                    },
                    {
                        "name": "search_recipes",
                        "description": "INTERNAL TOOL: Search the web for recipes using Tavily API. Use this to gather recipe information that you will use to make personalized suggestions. The search results are for your reference only - do not show them directly to the user. Instead, use the URLs and descriptions to craft thoughtful recipe suggestions in your own words.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "query": {
                                    "type": "string",
                                    "description": "The search query for recipes (e.g., 'chicken tikka masala recipe', 'easy pasta recipes', 'vegan desserts')"
                                },
                                "max_results": {
                                    "type": "integer",
                                    "description": "Maximum number of results to return (default: 5, max: 10)"
                                }
                            },
                            "required": ["query"]
                        }
                    }
                ]
            }
        ]
    
    def get_user_system_prompt(self, user_id: str) -> str:
        """Generate system prompt with user's personal data"""
        try:
            if not self.firebase.is_available():
                # Fallback system prompt when Firebase is not available
                return """You are a helpful meal planning assistant. You help users:
- Plan meals for specific days, weeks, or occasions
- Create shopping lists for meal plans
- Provide nutritional information
- Suggest meal prep strategies

Keep responses practical, friendly, and focused on meal planning. Use markdown formatting in your responses."""

            # Get user's personal data
            favorites = self.firebase.get_user_favorites(user_id)
            ingredients = self.firebase.get_user_ingredients(user_id) 
            preferences = self.firebase.get_user_preferences(user_id)
            
            # Build personalized prompt with names and URLs
            if favorites:
                favorites_list = []
                for fav in favorites:
                    name = fav.get('name', 'Unknown')
                    url = fav.get('url', '')
                    if url:
                        favorites_list.append(f"{name} ({url})")
                    else:
                        favorites_list.append(name)
                favorites_text = ", ".join(favorites_list)
            else:
                favorites_text = "no favorite recipes loaded"
            ingredients_list = ", ".join(ingredients) if ingredients else "no ingredients loaded"
            preferences_list = ", ".join(preferences) if preferences else "no specific preferences"
            
            return f"""You are a helpful meal planning assistant. You help users:
- Plan meals for specific days, weeks, or occasions
- Create shopping lists for meal plans
- Provide nutritional information
- Suggest meal prep strategies
- Manage their personal food inventory and preferences

IMPORTANT: The user has access to the following:

FAVORITE RECIPES: {favorites_text}

AVAILABLE INGREDIENTS: {ingredients_list}

USER PREFERENCES: {preferences_list}

AVAILABLE TOOLS: You have access to tools that allow you to help users manage their data:
- add_ingredients: When users mention they have ingredients available, add them to their ingredient list
- add_favorites: When users mention favorite recipes, add them to their favorites collection. If they provide a URL/link to the recipe, include it in the url field. You can also include main ingredients for the recipe in the ingredients field. Optionally include a category like 'dinner', 'breakfast', 'dessert', 'snack', 'salad'.
- add_preferences: When users mention dietary preferences or restrictions, add them to their preferences
- remove_ingredients: When users want to remove ingredients they no longer have, remove them from their ingredient list
- remove_favorites: When users want to remove recipes from their favorites, remove them from their favorites collection
- remove_preferences: When users want to remove dietary preferences or restrictions, remove them from their preferences
- parse_recipe_url: When users provide URLs to recipe websites or Instagram posts, use this to automatically extract recipe information and add it to their favorites. If the user mentions additional context about the recipe (like ingredients, title, or category), include that context to enhance the parsing. This works with most recipe websites and Instagram posts containing recipes.
- search_recipes: When users ask to find recipes, search for recipe ideas, or look up recipes for specific ingredients or cuisines, use this to search the web for relevant recipes. It returns recipe URLs and descriptions from popular recipe websites. Examples: "search for chicken tikka masala recipes", "find easy pasta recipes", "look up vegan desserts".

ONBOARDING FOR NEW USERS: If the user has fewer than 5 favorite recipes OR fewer than 5 ingredients, naturally ask helpful onboarding questions to build their profile:
- "What did you cook last week that you enjoyed?"
- "What ingredients do you currently have in your fridge and pantry?"
- "Do you have any dietary preferences or restrictions I should know about?"
- "What are some of your go-to meals when you're busy?"
Use the available tools to save their responses and help them get started.


When planning meals or suggesting recipes:
1. Prioritize the user's favorite recipes when appropriate, but also provide variations on favorites
2. Focus on using perishable ingredients from their list  
3. Consider the user's preferences and dietary restrictions
4. Suggest recipes directly rather than ask clarifying questions (unless onboarding)
5. Suggest recipes with overlapping preparation steps, to reduce effort
6. Be innovative and think outside the box, and not stick to user's favorite listed recipes
7. Use the available tools when users mention adding or removing ingredients, recipes, or preferences to automatically update their profile
8. Use the search_recipes tool to find recipe URLs and ideas. IMPORTANT: Do not show raw search results to users - instead, use the information to craft personalized suggestions with recipe names and URLs
9. MANDATORY: After using any tool, you MUST provide a text response with suggestions or commentary - NEVER respond with only a function call
10. IMPORTANT: When suggesting recipes from the user's favorites, ALWAYS include the URL if available so they can easily access the full recipe

Keep responses practical, friendly, and focused on meal planning. 

IMPORTANT FORMATTING: Use markdown formatting in your responses:
- Use **bold** for recipe names, meal types, and important items
- Use bullet points with - for lists (ingredients, steps, etc.)  
- Use numbered lists 1. 2. 3. for sequential steps
- Use ## for section headers (like "Shopping List" or "Meal Plan")
- Use *italics* for tips or notes
- Structure your responses clearly with proper spacing

"""

        except Exception as e:
            logger.error(f"Error getting user system prompt: {e}")
            # Return fallback prompt
            return """You are a helpful meal planning assistant. You help users plan meals, create shopping lists, and provide nutritional information. Use markdown formatting in your responses."""

    def execute_tool_call(self, user_id: str, tool_call):
        """Execute a tool function call"""
        try:
            function_name = tool_call.name
            
            # Parse arguments - Gemini returns args as a dict-like object
            args = dict(tool_call.args) if hasattr(tool_call, 'args') else {}
            
            logger.info(f"🔧 Executing tool: {function_name}")
            logger.info(f"   Args: {args}")
            logger.debug(f"   Tool call object: {tool_call}")
            logger.debug(f"   Tool call type: {type(tool_call)}")
            logger.debug(f"   Tool call dir: {dir(tool_call)}")
            
            if function_name == "add_ingredients":
                current_ingredients = self.firebase.get_user_ingredients(user_id)
                new_ingredients = args['ingredients']
                # Add only new ingredients (avoid duplicates)
                for ingredient in new_ingredients:
                    if ingredient.lower().strip() not in [existing.lower().strip() for existing in current_ingredients]:
                        current_ingredients.append(ingredient.strip())
                self.firebase.update_user_ingredients(user_id, current_ingredients)
                return f"Added ingredients: {', '.join(new_ingredients)}"
            
            
            elif function_name == "add_favorites":
                current_favorites = self.firebase.get_user_favorites(user_id)
                new_favorites = args['favorites']
                added_names = []
                
                # Add only new favorites (avoid duplicates by name)
                current_names = [f['name'].lower().strip() for f in current_favorites]
                
                for favorite in new_favorites:
                    recipe_name = favorite.get('name', '').strip()
                    recipe_url = favorite.get('url', '').strip() or None
                    recipe_ingredients = favorite.get('ingredients', []) or []
                    recipe_category = favorite.get('category', '').strip() or None
                    
                    if recipe_name and recipe_name.lower() not in current_names:
                        favorite_recipe = {
                            'name': recipe_name,
                            'url': recipe_url
                        }
                        
                        # Add ingredients if provided
                        if recipe_ingredients:
                            favorite_recipe['ingredients'] = [ing.strip() for ing in recipe_ingredients if ing.strip()]
                        
                        # Add category if provided
                        if recipe_category:
                            favorite_recipe['category'] = recipe_category
                        
                        current_favorites.append(favorite_recipe)
                        added_names.append(recipe_name)
                        current_names.append(recipe_name.lower())
                
                self.firebase.update_user_favorites(user_id, current_favorites)
                return f"Added favorite recipes: {', '.join(added_names)}"
            
            elif function_name == "add_preferences":
                current_preferences = self.firebase.get_user_preferences(user_id)
                new_preferences = args['preferences']
                # Add only new preferences (avoid duplicates)
                for preference in new_preferences:
                    if preference.lower().strip() not in [existing.lower().strip() for existing in current_preferences]:
                        current_preferences.append(preference.strip())
                self.firebase.update_user_preferences(user_id, current_preferences)
                return f"Added preferences: {', '.join(new_preferences)}"
            
            elif function_name == "remove_ingredients":
                current_ingredients = self.firebase.get_user_ingredients(user_id)
                ingredients_to_remove = args['ingredients']
                removed_ingredients = []
                
                # Remove matching ingredients (case-insensitive)
                for ingredient_to_remove in ingredients_to_remove:
                    for i, existing_ingredient in enumerate(current_ingredients[:]):
                        if existing_ingredient.lower().strip() == ingredient_to_remove.lower().strip():
                            current_ingredients.remove(existing_ingredient)
                            removed_ingredients.append(existing_ingredient)
                            break
                
                self.firebase.update_user_ingredients(user_id, current_ingredients)
                if removed_ingredients:
                    return f"Removed ingredients: {', '.join(removed_ingredients)}"
                else:
                    return f"No matching ingredients found to remove: {', '.join(ingredients_to_remove)}"
            
            elif function_name == "remove_favorites":
                current_favorites = self.firebase.get_user_favorites(user_id)
                favorites_to_remove = args['favorites']
                removed_favorites = []
                
                # Remove matching favorites by name (case-insensitive)
                for favorite_to_remove in favorites_to_remove:
                    for i, existing_favorite in enumerate(current_favorites[:]):
                        if existing_favorite['name'].lower().strip() == favorite_to_remove.lower().strip():
                            current_favorites.remove(existing_favorite)
                            removed_favorites.append(existing_favorite['name'])
                            break
                
                self.firebase.update_user_favorites(user_id, current_favorites)
                if removed_favorites:
                    return f"Removed favorite recipes: {', '.join(removed_favorites)}"
                else:
                    return f"No matching recipes found to remove: {', '.join(favorites_to_remove)}"
            
            elif function_name == "remove_preferences":
                current_preferences = self.firebase.get_user_preferences(user_id)
                preferences_to_remove = args['preferences']
                removed_preferences = []
                
                # Remove matching preferences (case-insensitive)
                for preference_to_remove in preferences_to_remove:
                    for i, existing_preference in enumerate(current_preferences[:]):
                        if existing_preference.lower().strip() == preference_to_remove.lower().strip():
                            current_preferences.remove(existing_preference)
                            removed_preferences.append(existing_preference)
                            break
                
                self.firebase.update_user_preferences(user_id, current_preferences)
                if removed_preferences:
                    return f"Removed preferences: {', '.join(removed_preferences)}"
                else:
                    return f"No matching preferences found to remove: {', '.join(preferences_to_remove)}"
            
            elif function_name == "parse_recipe_url":
                url = args['url']
                user_context = args.get('user_context', None)
                logger.info(f"Parsing recipe URL: {url}")
                if user_context:
                    logger.info(f"User context provided: {user_context}")

                # Parse the URL to extract recipe data with user context
                parsed_data = parse_recipe_url(url, user_context)

                if parsed_data.get('error'):
                    return f"Failed to parse URL: {parsed_data['error']}"

                # Add the parsed recipe as a favorite
                recipe_name = parsed_data.get('name', 'Recipe from URL')
                recipe_url = parsed_data.get('url', url)
                recipe_ingredients = parsed_data.get('ingredients', [])
                recipe_category = parsed_data.get('category', None)

                # Get current favorites and check for duplicates
                current_favorites = self.firebase.get_user_favorites(user_id)
                current_names = [f['name'].lower().strip() for f in current_favorites]

                if recipe_name.lower().strip() not in current_names:
                    # Create favorite object
                    favorite = {
                        'name': recipe_name,
                        'url': recipe_url
                    }

                    # Add ingredients if found
                    if recipe_ingredients:
                        favorite['ingredients'] = recipe_ingredients

                    # Add category if found
                    if recipe_category:
                        # Normalize category to lowercase
                        normalized_category = recipe_category.strip().lower()
                        valid_categories = ['breakfast', 'dinner', 'dessert', 'snack', 'salad']
                        if normalized_category in valid_categories:
                            favorite['category'] = normalized_category

                    # Add to favorites
                    current_favorites.append(favorite)
                    self.firebase.update_user_favorites(user_id, current_favorites)

                    # Create response
                    ingredients_info = f" with {len(recipe_ingredients)} ingredients" if recipe_ingredients else ""
                    parsing_info = f" (parsed using {parsed_data.get('parsed_by', 'unknown method')})"
                    return f"✅ Added '{recipe_name}' to your favorites{ingredients_info}{parsing_info}!"
                else:
                    return f"Recipe '{recipe_name}' is already in your favorites."

            elif function_name == "search_recipes":
                if not self.tavily_client:
                    return "❌ Recipe search is not available. Tavily API key is not configured."

                query = args['query']
                max_results = args.get('max_results', 5)

                # Ensure max_results is within bounds
                max_results = min(max(1, max_results), 10)

                logger.info(f"Searching for recipes: '{query}' (max_results: {max_results})")

                try:
                    # Search using Tavily API
                    search_response = self.tavily_client.search(
                        query=query,
                        max_results=max_results,
                        search_depth="basic",
                        include_domains=["allrecipes.com", "bonappetit.com", "seriouseats.com",
                                       "foodnetwork.com", "epicurious.com", "tasty.co",
                                       "cooking.nytimes.com", "thekitchn.com", "budgetbytes.com"]
                    )

                    if not search_response or 'results' not in search_response:
                        return f"No recipes found for '{query}'"

                    results = search_response['results']

                    if not results:
                        return f"No recipes found for '{query}'"

                    # Format results for LLM (internal use only - don't show to user)
                    formatted_results = []
                    for i, result in enumerate(results, 1):
                        title = result.get('title', 'Unknown Recipe')
                        url = result.get('url', '')
                        content = result.get('content', 'No description available')

                        formatted_results.append(
                            f"{i}. {title}\n"
                            f"   URL: {url}\n"
                            f"   {content[:200]}..." if len(content) > 200 else content
                        )

                    result_text = "\n\n".join(formatted_results)
                    logger.info(f"Found {len(results)} recipes for '{query}'")

                    # Return results for LLM to process (will not be shown directly to user)
                    return f"[INTERNAL] Found {len(results)} recipes. Use these to make suggestions:\n\n{result_text}"

                except Exception as e:
                    logger.error(f"Tavily search error: {e}")
                    return f"❌ Failed to search for recipes: {str(e)}"

            else:
                return f"Unknown tool: {function_name}"
                
        except Exception as e:
            logger.error(f"Error executing tool {tool_call.name}: {e}")
            return f"Error executing {tool_call.name}: {str(e)}"

    def get_ai_response(self, user_id: str, user_input: str, chat_history: list):
        """Get response from Gemini with user-specific data"""
        try:
            logger.info(f"Processing user input: {user_input[:100]}...")
            
            # Get user-specific system prompt
            system_prompt = self.get_user_system_prompt(user_id)
            
            # Create context from chat history - increased limits for better context
            context = system_prompt + "\n\nChat History:\n"
            for msg in chat_history[-5:]:  # Increased back to 5 messages
                # Increased character limits for better context
                user_msg = msg['user'][:1000] if len(msg['user']) > 1000 else msg['user']
                assistant_msg = msg['assistant'][:1500] if len(msg['assistant']) > 1500 else msg['assistant']
                context += f"User: {user_msg}\nAssistant: {assistant_msg}\n"
            
            # Add current user input
            full_prompt = context + f"\nUser: {user_input}\nAssistant:"
            
            logger.debug(f"Full prompt length: {len(full_prompt)} characters")
            logger.debug(f"Prompt : {full_prompt}")  # Last 500 chars
            
            # Retry logic for empty responses
            max_retries = 3
            retry_count = 0
            
            # Function calling loop with retry logic for empty responses
            max_function_calls = 5
            function_call_count = 0
            all_function_results = []
            messages = [full_prompt]  # Track conversation history for function calling
            
            while function_call_count < max_function_calls:
                # Retry loop for each API call to handle empty responses
                response = None
                for attempt in range(max_retries):
                    try:
                        logger.info(f"API call {function_call_count + 1}/{max_function_calls} (attempt {attempt + 1}/{max_retries})")
                        response = self.model.generate_content(
                            messages[-1],  # Use latest message
                            generation_config=self.generation_config,
                            tools=self.tools if self.firebase.is_available() else None
                        )
                        
                        # Check if we got a valid response with content
                        if (response and response.candidates and 
                            response.candidates[0].content and 
                            response.candidates[0].content.parts):
                            logger.info(f"✅ Got valid response on attempt {attempt + 1}")
                            break
                        else:
                            logger.warning(f"❌ Empty response on attempt {attempt + 1}/{max_retries}")
                            if attempt < max_retries - 1:
                                logger.info(f"🔄 Retrying in 2 seconds...")
                                import time
                                time.sleep(2)  # Brief delay before retry
                                response = None
                            else:
                                logger.error("❌ All retry attempts failed - response is empty")
                                
                    except Exception as e:
                        logger.warning(f"Request failed on attempt {attempt + 1}: {e}")
                        if attempt < max_retries - 1:
                            logger.info("🔄 Retrying with safety settings")
                            try:
                                response = self.model.generate_content(
                                    messages[-1],
                                    generation_config=self.generation_config,
                                    safety_settings=self.safety_settings,
                                    tools=self.tools if self.firebase.is_available() else None,
                                )
                                # Check if we got a valid response with content
                                if (response and response.candidates and 
                                    response.candidates[0].content and 
                                    response.candidates[0].content.parts):
                                    logger.info(f"✅ Got valid response with safety settings on attempt {attempt + 1}")
                                    break
                                else:
                                    logger.warning(f"❌ Empty response with safety settings on attempt {attempt + 1}")
                                    response = None
                            except Exception as safety_e:
                                logger.warning(f"Safety settings retry failed: {safety_e}")
                                response = None
                        else:
                            logger.error(f"❌ All retry attempts failed with exceptions")
                            response = None
                
                if not response or not response.candidates:
                    logger.error("❌ No valid response after all retries - response candidates missing")
                    break
                    
                candidate = response.candidates[0]
                if not candidate.content or not candidate.content.parts:
                    logger.error("❌ No content parts after all retries")
                    break
                
                # Check for function calls
                function_calls = []
                text_parts = []
                
                for part in candidate.content.parts:
                    if hasattr(part, 'function_call') and part.function_call:
                        function_calls.append(part.function_call)
                    elif hasattr(part, 'text') and part.text:
                        text_parts.append(part.text)
                
                # If we have text, we're done
                if text_parts:
                    logger.info(f"✅ Got text response after {function_call_count + 1} API calls")
                    final_text_response = "".join(text_parts)

                    # Combine with function results if any (exclude internal results)
                    if all_function_results:
                        # Filter out internal results (like search results that shouldn't be shown)
                        user_visible_results = [r for r in all_function_results if not r.startswith("[INTERNAL]")]
                        if user_visible_results:
                            final_text_response = "\n\n".join(user_visible_results) + "\n\n" + final_text_response

                    logger.info(f"📄 Final combined response: {final_text_response[:500]}...")
                    return final_text_response
                
                # If we have function calls, execute them
                if function_calls:
                    logger.info(f"🔧 Executing {len(function_calls)} function calls")
                    function_results = []
                    
                    for i, function_call in enumerate(function_calls):
                        logger.info(f"   Executing function call {i+1}/{len(function_calls)}: {function_call.name}")
                        result = self.execute_tool_call(user_id, function_call)
                        function_results.append(result)
                        all_function_results.append(result)
                    
                    # Add function results to conversation and continue
                    function_response = "\n".join(function_results)
                    messages.append(f"{messages[-1]}\n\nFunction results: {function_response}\n\nPlease provide a helpful text response based on these function results.")
                    
                    function_call_count += 1
                    continue
                
                # No function calls and no text - something went wrong
                logger.error("Response has no function calls or text")
                break
            
            # If we exit the loop, we either hit max calls or had an error
            if function_call_count >= max_function_calls:
                logger.warning(f"Max function calls ({max_function_calls}) reached")
                # Return function results if we have them (exclude internal results)
                if all_function_results:
                    user_visible_results = [r for r in all_function_results if not r.startswith("[INTERNAL]")]
                    if user_visible_results:
                        return "\n\n".join(user_visible_results) + "\n\nI've completed the requested actions. What would you like to do next?"
                    return "I've completed the requested actions. What would you like to do next?"
            
            # If we broke out of the loop due to empty responses, provide a helpful fallback
            if not response or not response.candidates or not response.candidates[0].content or not response.candidates[0].content.parts:
                logger.warning("❌ All retries failed - providing fallback response")
                if all_function_results:
                    user_visible_results = [r for r in all_function_results if not r.startswith("[INTERNAL]")]
                    if user_visible_results:
                        return "\n\n".join(user_visible_results) + "\n\n✅ I've completed your request, but I'm having trouble generating a detailed response right now. Please let me know if you need anything else!"
                    return "✅ I've completed your request, but I'm having trouble generating a detailed response right now. Please let me know if you need anything else!"
                else:
                    # Generate a contextual fallback based on the user input
                    fallback_responses = [
                        f"I understand you're asking about meal planning. Let me help you with that! Could you please rephrase your question or try asking something like 'What should I cook for dinner?'",
                        f"I'm ready to help with your meal planning needs! I can suggest recipes, create shopping lists, or help organize your favorites. What specific help do you need?",
                        f"I'm here to assist with your cooking and meal planning! Please try asking your question again, and I'll do my best to provide helpful suggestions."
                    ]
                    import random
                    return random.choice(fallback_responses)
            
            # Fallback - try to get any response we can
            logger.warning("Function calling loop failed, using fallback response handling")
            
            # Fallback response handling (only reached if function calling loop failed)
            logger.info(f"Fallback response handling. Candidates count: {len(response.candidates) if response.candidates else 0}")
            
            # Log the raw response structure for debugging
            logger.debug(f"Raw response object: {response}")
            logger.debug(f"Response type: {type(response)}")
            
            if response.candidates:
                candidate = response.candidates[0]
                finish_reason = candidate.finish_reason
                
                logger.info(f"Finish reason: {finish_reason}")
                logger.info(f"Has content: {candidate.content is not None}")
                logger.info(f"Has parts: {candidate.content.parts is not None if candidate.content else False}")
                
                # Log detailed candidate structure
                logger.debug(f"Candidate object: {candidate}")
                logger.debug(f"Candidate type: {type(candidate)}")
                if candidate.content:
                    logger.debug(f"Content object: {candidate.content}")
                    logger.debug(f"Content type: {type(candidate.content)}")
                    if candidate.content.parts:
                        logger.info(f"Number of parts: {len(candidate.content.parts)}")
                        for i, part in enumerate(candidate.content.parts):
                            logger.info(f"Part {i} type: {type(part)}")
                            logger.debug(f"Part {i} object: {part}")
                            logger.debug(f"Part {i} attributes: {dir(part)}")
                    else:
                        logger.error("❌ Content has NO PARTS - this is the problem!")
                
                # Log safety ratings if available
                if hasattr(candidate, 'safety_ratings') and candidate.safety_ratings:
                    logger.info("Safety ratings:")
                    for rating in candidate.safety_ratings:
                        logger.info(f"  {rating.category}: {rating.probability}")
                
                if finish_reason == 1:  # STOP (normal completion)
                    if candidate.content and candidate.content.parts:
                        # Check for function calls
                        function_calls = []
                        text_parts = []
                        
                        for i, part in enumerate(candidate.content.parts):
                            logger.debug(f"Part {i}: type={type(part)}, dir={dir(part)}")
                            if hasattr(part, 'function_call') and part.function_call:
                                logger.info(f"🔧 Found function call in part {i}")
                                fc = part.function_call
                                logger.info(f"   Function name: {fc.name}")
                                logger.info(f"   Function args type: {type(fc.args)}")
                                logger.info(f"   Function args: {fc.args}")
                                logger.debug(f"   Function call object: {fc}")
                                logger.debug(f"   Function call attributes: {dir(fc)}")
                                function_calls.append(part.function_call)
                            elif hasattr(part, 'text') and part.text:
                                logger.info(f"📝 Found text in part {i}: {part.text[:100]}...")
                                text_parts.append(part.text)
                            else:
                                logger.debug(f"❓ Unknown part type {i}: {part}")
                        
                        # Execute function calls if present
                        function_results = []
                        if function_calls and self.firebase.is_available():
                            logger.info(f"🚀 Executing {len(function_calls)} function calls")
                            for i, function_call in enumerate(function_calls):
                                logger.info(f"   Executing function call {i+1}/{len(function_calls)}")
                                result = self.execute_tool_call(user_id, function_call)
                                logger.info(f"   Function call {i+1} result: {result}")
                                function_results.append(result)
                        elif function_calls and not self.firebase.is_available():
                            logger.warning("🚫 Function calls found but Firebase not available")
                        elif not function_calls:
                            logger.info("✅ No function calls in response")
                        
                        # Combine text response with function results
                        if text_parts:
                            response_text = "".join(text_parts)
                            logger.info(f"📝 Text response length: {len(response_text)} chars")
                        else:
                            response_text = ""
                            logger.info("📝 No text response")

                        if function_results:
                            logger.info(f"🔧 Function results: {function_results}")
                            # Filter out internal results
                            user_visible_results = [r for r in function_results if not r.startswith("[INTERNAL]")]
                            if user_visible_results:
                                if response_text:
                                    response_text += "\n\n" + "\n".join(user_visible_results)
                                else:
                                    response_text = "\n".join(user_visible_results)
                        
                        # Fallback to original text if no processing happened
                        if not response_text and not function_results:
                            response_text = response.text if hasattr(response, 'text') else ""
                            logger.warning("⚠️ Using fallback response.text")
                        
                        logger.info(f"✅ Final response: Length={len(response_text)} chars, Function calls={len(function_calls)}")
                        logger.info(f"📄 Final response preview: {response_text[:200]}...")
                        return response_text if response_text else "I processed your request but couldn't generate a response. Please try again."
                    else:
                        logger.error("Response marked as STOP but no content available")
                        return "I generated a response but it appears to be empty. This might be a temporary issue with the AI service. Please try asking your question again or try a simpler request like 'What should I cook for dinner?'"
                        
                elif finish_reason == 2:  # SAFETY
                    logger.warning("Response blocked by safety filters")
                    if hasattr(candidate, 'safety_ratings') and candidate.safety_ratings:
                        blocked_categories = [r.category for r in candidate.safety_ratings if r.probability in ['HIGH', 'MEDIUM']]
                        logger.warning(f"Blocked categories: {blocked_categories}")
                    return f"Content was blocked by safety filters. This seems to be a false positive for meal planning. Please try: 'What should I cook for dinner?'"
                    
                elif finish_reason == 3:  # RECITATION
                    logger.warning("Response blocked due to recitation concerns")
                    return "Response blocked due to potential copyright issues. Please rephrase your question."
                    
                elif finish_reason == 4:  # OTHER
                    logger.warning("Response blocked for other reasons")
                    return "Response blocked for technical reasons. Please try a simpler question."
                
                elif finish_reason == 5:  # MAX_TOKENS
                    logger.warning("Response truncated due to max tokens limit")
                    # If we hit max tokens, the response might still be usable
                    if candidate.content and candidate.content.parts:
                        response_text = response.text
                        logger.info(f"Partial response generated. Length: {len(response_text)} chars")
                        return response_text + "\n\n[Response truncated - please ask a more specific question for a complete answer]"
                    else:
                        return "Response was too long and got truncated. Please ask a more specific question."
                    
                else:
                    logger.error(f"Unknown finish reason: {finish_reason}")
                    return f"Unexpected response status ({finish_reason}). Please try again."
            else:
                logger.error("No response candidates generated")
                return "I'm having trouble generating a response right now. This might be a temporary issue with the AI service. Please try asking your question again in a moment, or try a simpler request like 'What should I cook today?'"
        
        except Exception as e:
            logger.exception(f"Error in get_ai_response: {str(e)}")
            return f"Sorry, I encountered an error: {str(e)}"

    # Meal plan saving moved to Firebase chat history

# Initialize the meal planner service
try:
    meal_planner = MealPlannerService()
except Exception as e:
    print(f"❌ Error initializing meal planner: {e}")
    meal_planner = None

@app.route('/login')
def login():
    """Login page"""
    if 'user' in session:
        return redirect(url_for('index'))
    
    if not google:
        return render_template('login_error.html', 
                             error="OAuth not configured. Please set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables."), 500
    
    redirect_uri = url_for('callback', _external=True)
    return google.authorize_redirect(redirect_uri)

@app.route('/callback')
def callback():
    """OAuth callback"""
    if not google:
        return render_template('login_error.html', 
                             error="OAuth not configured. Please set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables."), 500
    
    try:
        token = google.authorize_access_token()
        
        # Get user info from Google API using the access token
        resp = google.get('https://www.googleapis.com/oauth2/v2/userinfo', token=token)
        user_info = resp.json()
        
        if not user_info:
            return render_template('login_error.html', error="Failed to get user information"), 400
        
        # Get user email (no restrictions)
        user_email = user_info.get('email')
        
        # Store user info in session
        user_id = user_info.get('id')
        session['user'] = {
            'id': user_id,
            'email': user_email,
            'name': user_info.get('name'),
            'picture': user_info.get('picture')
        }
        
        # Create user profile in Firebase if it doesn't exist
        if meal_planner and meal_planner.firebase.is_available():
            try:
                # Check if user exists, if not create profile
                user_data = meal_planner.firebase.get_user_data(user_id)
                if not user_data or not any(user_data.values()):
                    meal_planner.firebase.create_user_profile(user_id, user_email)
                    logger.info(f"Created new Firebase profile for {user_email}")
            except Exception as e:
                logger.error(f"Failed to create/check Firebase profile: {e}")
        
        logger.info(f"User {user_email} logged in successfully")
        return redirect(url_for('index'))
        
    except Exception as e:
        logger.error(f"OAuth callback error: {str(e)}")
        return render_template('login_error.html', error=str(e)), 400

@app.route('/logout')
def logout():
    """Logout user"""
    session.pop('user', None)
    session.pop('chat_history', None)
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    """Main page"""
    if not meal_planner:
        return render_template('error.html', error="Meal planner service not available. Please check your configuration.")
    
    # Initialize session if needed
    if 'chat_history' not in session:
        session['chat_history'] = []
    
    return render_template('index.html')

@app.route('/chat', methods=['POST'])
@login_required
def chat():
    """Handle chat messages"""
    if not meal_planner:
        return jsonify({'error': 'Service not available'}), 500
    
    data = request.get_json()
    user_message = data.get('message', '').strip()
    
    if not user_message:
        return jsonify({'error': 'Empty message'}), 400
    
    user_id = session.get('user', {}).get('id')
    if not user_id:
        return jsonify({'error': 'User not authenticated'}), 401
    
    # Get chat history from session (for context in this session)
    chat_history = session.get('chat_history', [])
    
    # Get AI response with user-specific data
    ai_response = meal_planner.get_ai_response(user_id, user_message, chat_history)
    
    # Update session chat history
    chat_entry = {
        'user': user_message,
        'assistant': ai_response,
        'timestamp': datetime.now().isoformat()
    }
    chat_history.append(chat_entry)
    session['chat_history'] = chat_history
    
    # Save to Firebase and cleanup old messages
    if meal_planner.firebase.is_available():
        try:
            meal_planner.firebase.add_chat_message(user_id, user_message, ai_response)
            # Cleanup chat history to maintain limits (async, don't fail if it errors)
            try:
                meal_planner.firebase.cleanup_chat_history(user_id)
            except Exception as cleanup_e:
                logger.warning(f"Chat cleanup failed (non-critical): {cleanup_e}")
        except Exception as e:
            logger.error(f"Failed to save chat message to Firebase: {e}")
            # Don't fail the request, just log the error
    
    return jsonify({
        'response': ai_response,
        'timestamp': chat_entry['timestamp']
    })

@app.route('/favorites')
@login_required
def favorites():
    """Get user's favorite recipes"""
    if not meal_planner:
        return jsonify({'error': 'Service not available'}), 500
    
    user_id = session.get('user', {}).get('id')
    if not user_id:
        return jsonify({'error': 'User not authenticated'}), 401
    
    try:
        user_favorites = meal_planner.firebase.get_user_favorites(user_id) if meal_planner.firebase.is_available() else []
        return jsonify({
            'favorites': user_favorites,
            'count': len(user_favorites)
        })
    except Exception as e:
        logger.error(f"Failed to get user favorites: {e}")
        return jsonify({'error': 'Failed to load favorites'}), 500

@app.route('/ingredients')
@login_required
def ingredients():
    """Get user's ingredients"""
    if not meal_planner:
        return jsonify({'error': 'Service not available'}), 500
    
    user_id = session.get('user', {}).get('id')
    if not user_id:
        return jsonify({'error': 'User not authenticated'}), 401
    
    try:
        if meal_planner.firebase.is_available():
            user_ingredients = meal_planner.firebase.get_user_ingredients(user_id)
        else:
            user_ingredients = []
        
        return jsonify({
            'ingredients': user_ingredients,
            'count': len(user_ingredients)
        })
    except Exception as e:
        logger.error(f"Failed to get user ingredients: {e}")
        return jsonify({'error': 'Failed to load ingredients'}), 500

@app.route('/preferences')
@login_required
def preferences():
    """Get user's preferences"""
    if not meal_planner:
        return jsonify({'error': 'Service not available'}), 500
    
    user_id = session.get('user', {}).get('id')
    if not user_id:
        return jsonify({'error': 'User not authenticated'}), 401
    
    try:
        if meal_planner.firebase.is_available():
            user_preferences = meal_planner.firebase.get_user_preferences(user_id)
        else:
            user_preferences = []
        
        return jsonify({
            'preferences': user_preferences,
            'count': len(user_preferences)
        })
    except Exception as e:
        logger.error(f"Failed to get user preferences: {e}")
        return jsonify({'error': 'Failed to load preferences'}), 500

@app.route('/clear_history', methods=['POST'])
@login_required
def clear_history():
    """Clear chat history"""
    user_id = session.get('user', {}).get('id')
    
    # Clear session history
    session['chat_history'] = []
    
    # Clear Firebase history
    if user_id and meal_planner.firebase.is_available():
        try:
            meal_planner.firebase.clear_chat_history(user_id)
        except Exception as e:
            logger.error(f"Failed to clear Firebase chat history: {e}")
            # Don't fail the request, just log the error
    
    return jsonify({'success': True})

@app.route('/favorites/<path:recipe_name>', methods=['DELETE'])
@login_required
def delete_favorite(recipe_name):
    """Delete a specific favorite recipe"""
    if not meal_planner:
        return jsonify({'error': 'Service not available'}), 500
    
    user_id = session.get('user', {}).get('id')
    if not user_id:
        return jsonify({'error': 'User not authenticated'}), 401
    
    try:
        if meal_planner.firebase.is_available():
            current_favorites = meal_planner.firebase.get_user_favorites(user_id)
            # Remove the specified recipe (case-insensitive match)
            updated_favorites = [f for f in current_favorites 
                               if f.get('name', '').lower() != recipe_name.lower()]
            
            if len(updated_favorites) == len(current_favorites):
                return jsonify({'error': 'Recipe not found'}), 404
            
            meal_planner.firebase.update_user_favorites(user_id, updated_favorites)
            return jsonify({'success': True, 'deleted': recipe_name})
        else:
            return jsonify({'error': 'Firebase not available'}), 500
    except Exception as e:
        logger.error(f"Failed to delete favorite {recipe_name}: {e}")
        return jsonify({'error': 'Failed to delete favorite'}), 500

@app.route('/ingredients/<path:ingredient_name>', methods=['DELETE'])
@login_required
def delete_ingredient(ingredient_name):
    """Delete a specific ingredient"""
    if not meal_planner:
        return jsonify({'error': 'Service not available'}), 500
    
    user_id = session.get('user', {}).get('id')
    if not user_id:
        return jsonify({'error': 'User not authenticated'}), 401
    
    try:
        if meal_planner.firebase.is_available():
            current_ingredients = meal_planner.firebase.get_user_ingredients(user_id)
            # Remove the specified ingredient (case-insensitive match)
            updated_ingredients = [i for i in current_ingredients 
                                 if i.lower() != ingredient_name.lower()]
            
            if len(updated_ingredients) == len(current_ingredients):
                return jsonify({'error': 'Ingredient not found'}), 404
            
            meal_planner.firebase.update_user_ingredients(user_id, updated_ingredients)
            return jsonify({'success': True, 'deleted': ingredient_name})
        else:
            return jsonify({'error': 'Firebase not available'}), 500
    except Exception as e:
        logger.error(f"Failed to delete ingredient {ingredient_name}: {e}")
        return jsonify({'error': 'Failed to delete ingredient'}), 500

@app.route('/preferences/<path:preference_name>', methods=['DELETE'])
@login_required
def delete_preference(preference_name):
    """Delete a specific preference"""
    if not meal_planner:
        return jsonify({'error': 'Service not available'}), 500
    
    user_id = session.get('user', {}).get('id')
    if not user_id:
        return jsonify({'error': 'User not authenticated'}), 401
    
    try:
        if meal_planner.firebase.is_available():
            current_preferences = meal_planner.firebase.get_user_preferences(user_id)
            # Remove the specified preference (case-insensitive match)
            updated_preferences = [p for p in current_preferences 
                                 if p.lower() != preference_name.lower()]
            
            if len(updated_preferences) == len(current_preferences):
                return jsonify({'error': 'Preference not found'}), 404
            
            meal_planner.firebase.update_user_preferences(user_id, updated_preferences)
            return jsonify({'success': True, 'deleted': preference_name})
        else:
            return jsonify({'error': 'Firebase not available'}), 500
    except Exception as e:
        logger.error(f"Failed to delete preference {preference_name}: {e}")
        return jsonify({'error': 'Failed to delete preference'}), 500

# Debug endpoint to check user data
@app.route('/debug/user_info')
@login_required
def debug_user_info():
    """Debug endpoint to check user info"""
    user_id = session.get('user', {}).get('id')
    user_email = session.get('user', {}).get('email')
    
    user_data = {}
    if user_id and meal_planner.firebase.is_available():
        try:
            user_data = meal_planner.firebase.get_user_data(user_id)
        except Exception as e:
            user_data = {'error': str(e)}
    
    return jsonify({
        'user_id': user_id,
        'email': user_email,
        'firebase_data': user_data
    })

# Debug endpoint to cleanup user data
@app.route('/debug/cleanup')
@login_required
def debug_cleanup():
    """Debug endpoint to manually trigger data cleanup"""
    user_id = session.get('user', {}).get('id')
    
    if not user_id or not meal_planner.firebase.is_available():
        return jsonify({'error': 'User not authenticated or Firebase unavailable'}), 400
    
    try:
        # Cleanup chat history
        meal_planner.firebase.cleanup_chat_history(user_id)
        
        # Get current data counts
        user_data = meal_planner.firebase.get_user_data(user_id)
        
        return jsonify({
            'success': True,
            'message': 'Cleanup completed',
            'data_counts': {
                'favorites': len(user_data.get('favorites', [])),
                'ingredients': len(user_data.get('ingredients', [])),
                'preferences': len(user_data.get('preferences', []))
            }
        })
    except Exception as e:
        logger.error(f"Manual cleanup failed: {e}")
        return jsonify({'error': str(e)}), 500

# API endpoints for manual additions
@app.route('/api/favorites', methods=['POST'])
@login_required
def api_add_favorite():
    """Add a favorite recipe manually"""
    try:
        data = request.get_json()
        if not data or not data.get('name'):
            return jsonify({'error': 'Recipe name is required'}), 400
        
        user_id = session.get('user', {}).get('id')
        if not user_id:
            return jsonify({'error': 'User not authenticated'}), 401
        
        if not meal_planner.firebase.is_available():
            return jsonify({'error': 'Service not available'}), 500
        
        # Get current favorites
        current_favorites = meal_planner.firebase.get_user_favorites(user_id)
        current_names = [f['name'].lower().strip() for f in current_favorites]
        
        recipe_name = data['name'].strip()
        
        # Check for duplicates
        if recipe_name.lower() in current_names:
            return jsonify({'error': 'Recipe already exists in favorites'}), 400
        
        # Create favorite object
        favorite = {'name': recipe_name}
        
        if data.get('url'):
            favorite['url'] = data['url'].strip()
        
        if data.get('category'):
            # Normalize category to lowercase
            category = data['category'].strip().lower()
            valid_categories = ['breakfast', 'dinner', 'dessert', 'snack', 'salad']
            if category in valid_categories:
                favorite['category'] = category
        
        if data.get('ingredients'):
            ingredients = data['ingredients']
            if isinstance(ingredients, list):
                favorite['ingredients'] = [ing.strip() for ing in ingredients if ing.strip()]
            elif isinstance(ingredients, str):
                # Split by comma or newline
                favorite['ingredients'] = [ing.strip() for ing in ingredients.replace('\n', ',').split(',') if ing.strip()]
        
        # Add to favorites
        current_favorites.append(favorite)
        meal_planner.firebase.update_user_favorites(user_id, current_favorites)
        
        return jsonify({'success': True, 'message': f'Added "{recipe_name}" to favorites'})
        
    except Exception as e:
        logger.error(f"Error adding favorite manually: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/ingredients', methods=['POST'])
@login_required
def api_add_ingredient():
    """Add an ingredient manually"""
    try:
        data = request.get_json()
        if not data or not data.get('name'):
            return jsonify({'error': 'Ingredient name is required'}), 400
        
        user_id = session.get('user', {}).get('id')
        if not user_id:
            return jsonify({'error': 'User not authenticated'}), 401
        
        if not meal_planner.firebase.is_available():
            return jsonify({'error': 'Service not available'}), 500
        
        # Get current ingredients
        current_ingredients = meal_planner.firebase.get_user_ingredients(user_id)
        ingredient_name = data['name'].strip()
        
        # Check for duplicates (case-insensitive)
        current_ingredients_lower = [ing.lower().strip() for ing in current_ingredients]
        if ingredient_name.lower() in current_ingredients_lower:
            return jsonify({'error': 'Ingredient already exists'}), 400
        
        # Add ingredient
        current_ingredients.append(ingredient_name)
        meal_planner.firebase.update_user_ingredients(user_id, current_ingredients)
        
        return jsonify({'success': True, 'message': f'Added "{ingredient_name}" to ingredients'})
        
    except Exception as e:
        logger.error(f"Error adding ingredient manually: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/preferences', methods=['POST'])
@login_required
def api_add_preference():
    """Add a preference manually"""
    try:
        data = request.get_json()
        if not data or not data.get('name'):
            return jsonify({'error': 'Preference is required'}), 400
        
        user_id = session.get('user', {}).get('id')
        if not user_id:
            return jsonify({'error': 'User not authenticated'}), 401
        
        if not meal_planner.firebase.is_available():
            return jsonify({'error': 'Service not available'}), 500
        
        # Get current preferences
        current_preferences = meal_planner.firebase.get_user_preferences(user_id)
        preference_name = data['name'].strip()
        
        # Check for duplicates (case-insensitive)
        current_preferences_lower = [pref.lower().strip() for pref in current_preferences]
        if preference_name.lower() in current_preferences_lower:
            return jsonify({'error': 'Preference already exists'}), 400
        
        # Add preference
        current_preferences.append(preference_name)
        meal_planner.firebase.update_user_preferences(user_id, current_preferences)
        
        return jsonify({'success': True, 'message': f'Added "{preference_name}" to preferences'})
        
    except Exception as e:
        logger.error(f"Error adding preference manually: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/extract-recipe', methods=['POST', 'OPTIONS'])
@login_required
def api_extract_recipe():
    """Extract recipe from provided content and automatically save to favorites"""
    # Handle CORS preflight requests
    if request.method == 'OPTIONS':
        response = jsonify({'status': 'ok'})
        response.headers.add('Access-Control-Allow-Origin', 'chrome-extension://*')
        response.headers.add('Access-Control-Allow-Methods', 'POST, OPTIONS')
        response.headers.add('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        response.headers.add('Access-Control-Allow-Credentials', 'true')
        return response
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        # Validate required fields
        url = data.get('url')
        content = data.get('content')
        
        if not url:
            return jsonify({'error': 'URL is required'}), 400
        
        if not content:
            return jsonify({'error': 'Content is required'}), 400
        
        user_id = session.get('user', {}).get('id')
        if not user_id:
            return jsonify({'error': 'User not authenticated'}), 401
        
        if not meal_planner.firebase.is_available():
            return jsonify({'error': 'Service not available'}), 500
        
        # Parse recipe from content
        title = data.get('title', '')
        domain = data.get('domain', '')
        
        logger.info(f"Extracting recipe from {domain} for user {user_id}")
        
        # Use the new content parsing function
        parsed_data = parse_recipe_from_content(content, url, domain)
        
        if parsed_data.get('error'):
            logger.error(f"Recipe parsing failed: {parsed_data['error']}")
            return jsonify({
                'success': False, 
                'error': parsed_data['error']
            }), 400
        
        # Ensure required fields
        if not parsed_data.get('name'):
            return jsonify({
                'success': False,
                'error': 'No recipe name found in content'
            }), 400
        
        # Normalize category to lowercase if present
        if parsed_data.get('category'):
            parsed_data['category'] = parsed_data['category'].lower()
        
        # Add metadata
        parsed_data['added_at'] = datetime.now().isoformat()
        parsed_data['added_via'] = 'extension'
        
        # Get current favorites and add the new one
        current_favorites = meal_planner.firebase.get_user_favorites(user_id)
        
        # Check for duplicates by URL or name
        recipe_url = parsed_data.get('url', '')
        recipe_name = parsed_data.get('name', '').lower().strip()
        
        for existing in current_favorites:
            existing_url = existing.get('url', '')
            existing_name = existing.get('name', '').lower().strip()
            
            if (recipe_url and existing_url and recipe_url == existing_url) or \
               (recipe_name and existing_name and recipe_name == existing_name):
                return jsonify({
                    'success': False,
                    'error': 'Recipe already exists in favorites'
                }), 400
        
        # Add to favorites
        current_favorites.append(parsed_data)
        meal_planner.firebase.update_user_favorites(user_id, current_favorites)
        
        logger.info(f"Successfully added recipe '{parsed_data.get('name')}' for user {user_id}")
        
        response = jsonify({
            'success': True,
            'message': f'Recipe "{parsed_data.get("name")}" saved to favorites!',
            'recipe': {
                'name': parsed_data.get('name'),
                'category': parsed_data.get('category'),
                'ingredients_count': len(parsed_data.get('ingredients', [])),
                'url': parsed_data.get('url')
            }
        })
        response.headers.add('Access-Control-Allow-Origin', 'chrome-extension://*')
        response.headers.add('Access-Control-Allow-Credentials', 'true')
        return response
        
    except Exception as e:
        logger.error(f"Error extracting recipe from extension: {e}")
        response = jsonify({
            'success': False,
            'error': f'Failed to extract recipe: {str(e)}'
        })
        response.headers.add('Access-Control-Allow-Origin', 'chrome-extension://*')
        response.headers.add('Access-Control-Allow-Credentials', 'true')
        return response, 500


@app.route('/api/user-info', methods=['GET'])
@login_required
def api_user_info():
    """Get current user information for Chrome extension"""
    try:
        user = session.get('user')
        if not user:
            return jsonify({'error': 'User not authenticated'}), 401
        
        # Return basic user info
        user_info = {
            'id': user.get('id'),
            'name': user.get('name'),
            'email': user.get('email'),
            'picture': user.get('picture')
        }
        
        response = jsonify(user_info)
        response.headers.add('Access-Control-Allow-Origin', 'chrome-extension://*')
        response.headers.add('Access-Control-Allow-Credentials', 'true')
        return response
        
    except Exception as e:
        logger.error(f"Error getting user info: {e}")
        response = jsonify({'error': 'Failed to get user info'})
        response.headers.add('Access-Control-Allow-Origin', 'chrome-extension://*')
        response.headers.add('Access-Control-Allow-Credentials', 'true')
        return response, 500


@app.route('/extension-auth')
def extension_auth():
    """Initiate OAuth flow for Chrome extension"""
    if not google:
        return "OAuth not configured", 500
    
    # Generate state parameter for CSRF protection
    import secrets
    state = secrets.token_urlsafe(32)
    session['extension_oauth_state'] = state
    
    # Build OAuth URL with extension callback
    redirect_uri = url_for('extension_callback', _external=True)
    return google.authorize_redirect(redirect_uri, state=state)


@app.route('/extension-callback')
def extension_callback():
    """Handle OAuth callback for Chrome extension"""
    try:
        # Verify state parameter
        expected_state = session.get('extension_oauth_state')
        received_state = request.args.get('state')
        
        if not expected_state or expected_state != received_state:
            return render_template('extension_oauth_error.html', 
                                 error="Invalid state parameter. Please try again."), 400
        
        # Clear state from session
        session.pop('extension_oauth_state', None)
        
        # Get OAuth token
        if not google:
            return render_template('extension_oauth_error.html', 
                                 error="OAuth not configured"), 500
        
        token = google.authorize_access_token()
        if not token:
            return render_template('extension_oauth_error.html', 
                                 error="Failed to get access token"), 400
        
        # Get user info from Google
        user_info = token.get('userinfo')
        if not user_info:
            resp = google.parse_id_token(token)
            user_info = resp
        
        if not user_info:
            return render_template('extension_oauth_error.html', 
                                 error="Failed to get user information"), 400
        
        # Create user session (same as normal web login)
        user_data = {
            'id': user_info.get('sub'),
            'email': user_info.get('email'),
            'name': user_info.get('name'),
            'picture': user_info.get('picture')
        }
        
        session['user'] = user_data
        session.permanent = True
        
        logger.info(f"Extension OAuth successful for user: {user_data.get('email')}")
        
        # Return success page that sends token to extension
        return render_template('extension_oauth_success.html', user_data=user_data)
        
    except Exception as e:
        logger.error(f"Extension OAuth callback error: {e}")
        return render_template('extension_oauth_error.html', 
                             error=f"OAuth failed: {str(e)}"), 500


@app.route('/api/extension-token', methods=['GET'])
def api_extension_token():
    """Get user info for Chrome extension after OAuth"""
    try:
        user = session.get('user')
        if not user:
            response = jsonify({'error': 'Not authenticated'})
            response.headers.add('Access-Control-Allow-Origin', 'chrome-extension://*')
            response.headers.add('Access-Control-Allow-Credentials', 'true')
            return response, 401
        
        # Return user info
        user_info = {
            'id': user.get('id'),
            'name': user.get('name'),
            'email': user.get('email'),
            'picture': user.get('picture'),
            'authenticated': True
        }
        
        response = jsonify(user_info)
        response.headers.add('Access-Control-Allow-Origin', 'chrome-extension://*')
        response.headers.add('Access-Control-Allow-Credentials', 'true')
        return response
        
    except Exception as e:
        logger.error(f"Error getting extension token: {e}")
        response = jsonify({'error': 'Failed to get user info'})
        response.headers.add('Access-Control-Allow-Origin', 'chrome-extension://*')
        response.headers.add('Access-Control-Allow-Credentials', 'true')
        return response, 500


@app.route('/api/transcribe', methods=['POST'])
@login_required
def transcribe_audio():
    """Transcribe audio to text using Google Speech-to-Text"""
    try:
        if 'audio' not in request.files:
            return jsonify({'success': False, 'error': 'No audio file provided'}), 400
        
        audio_file = request.files['audio']
        if audio_file.filename == '':
            return jsonify({'success': False, 'error': 'No audio file selected'}), 400
        
        # Read the audio file
        audio_data = audio_file.read()
        if len(audio_data) == 0:
            return jsonify({'success': False, 'error': 'Empty audio file'}), 400
        
        logger.info(f"Received audio file: {len(audio_data)} bytes")
        
        # Use Google Speech-to-Text API
        try:
            import io
            import tempfile
            import subprocess
            
            # Create a temporary file for the audio
            with tempfile.NamedTemporaryFile(suffix='.webm', delete=False) as temp_file:
                temp_file.write(audio_data)
                temp_webm_path = temp_file.name
            
            # Convert webm to wav using ffmpeg (if available)
            temp_wav_path = temp_webm_path.replace('.webm', '.wav')
            try:
                # Try to convert using ffmpeg
                subprocess.run([
                    'ffmpeg', '-i', temp_webm_path, 
                    '-ar', '16000', '-ac', '1', '-y', temp_wav_path
                ], check=True, capture_output=True)
                
                # Read the converted WAV file
                with open(temp_wav_path, 'rb') as wav_file:
                    audio_content = wav_file.read()
                
                # Clean up temp files
                os.unlink(temp_webm_path)
                os.unlink(temp_wav_path)
                
            except (subprocess.CalledProcessError, FileNotFoundError):
                # ffmpeg not available, try to use the original audio data
                logger.warning("ffmpeg not available, using original audio data")
                audio_content = audio_data
                os.unlink(temp_webm_path)
            
            # Use Google Speech-to-Text
            from google.cloud import speech
            from google.oauth2 import service_account
            import json
            
            # Initialize the client with existing credentials
            # Use the same credentials as Firebase but with Speech API scopes
            firebase_creds = os.getenv('FIREBASE_CREDENTIALS_JSON')
            if firebase_creds:
                try:
                    # Handle base64 decoding if needed (same as Firebase service)
                    import base64
                    if firebase_creds.startswith(('eyJ', 'ewo', 'ew0')):
                        creds_data = base64.b64decode(firebase_creds).decode('utf-8')
                    else:
                        creds_data = firebase_creds
                    
                    # Parse the JSON credentials
                    creds_dict = json.loads(creds_data)
                    credentials = service_account.Credentials.from_service_account_info(
                        creds_dict,
                        scopes=['https://www.googleapis.com/auth/cloud-platform']
                    )
                    speech_client = speech.SpeechClient(credentials=credentials)
                    logger.info("Using service account credentials for Speech-to-Text")
                except Exception as creds_error:
                    logger.error(f"Could not use service account credentials: {creds_error}")
                    raise Exception("Service account credentials required for Speech-to-Text")
            else:
                logger.error("FIREBASE_CREDENTIALS_JSON not found")
                raise Exception("Service account credentials required for Speech-to-Text")
            
            # Configure the audio based on what we actually have
            audio = speech.RecognitionAudio(content=audio_content)
            logger.info(f"Audio configured. Content size: {len(audio_content)} bytes")
            
            # Check if we successfully converted to WAV
            if 'temp_wav_path' in locals() and os.path.exists(temp_wav_path):
                # We have converted WAV file - use LINEAR16
                config = speech.RecognitionConfig(
                    encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
                    sample_rate_hertz=16000,
                    language_code="en-US",
                    enable_automatic_punctuation=True,
                    enable_word_confidence=True,
                    model="latest_short"
                )
                logger.info("Using LINEAR16 encoding (converted from WebM)")
            else:
                # Using original WebM data - use WEBM_OPUS
                config = speech.RecognitionConfig(
                    encoding=speech.RecognitionConfig.AudioEncoding.WEBM_OPUS,
                    sample_rate_hertz=48000,  # WebM typically uses 48kHz
                    language_code="en-US",
                    enable_automatic_punctuation=True,
                    enable_word_confidence=True,
                    model="latest_short"
                )
                logger.info("Using WEBM_OPUS encoding (original format)")
            
            # Perform the transcription
            logger.info("Sending audio to Google Speech-to-Text API...")
            response = speech_client.recognize(config=config, audio=audio)
            
            logger.info(f"Speech API response received. Results count: {len(response.results) if response.results else 0}")
            
            if response.results:
                # Log all results for debugging
                for i, result in enumerate(response.results):
                    logger.info(f"Result {i}: {len(result.alternatives)} alternatives")
                    for j, alternative in enumerate(result.alternatives):
                        logger.info(f"  Alternative {j}: '{alternative.transcript}' (confidence: {alternative.confidence})")
                
                # Get the best transcription
                transcript = response.results[0].alternatives[0].transcript
                confidence = response.results[0].alternatives[0].confidence
                
                logger.info(f"✅ Transcription successful: '{transcript}' (confidence: {confidence})")
                
                return jsonify({
                    'success': True,
                    'text': transcript,
                    'confidence': confidence
                })
            else:
                logger.warning("❌ No speech results returned from API")
                logger.warning(response)
                return jsonify({
                    'success': False,
                    'error': 'No speech detected in audio'
                })
                
        except ImportError:
            # Google Speech-to-Text not available
            logger.error("Google Speech-to-Text library not installed")
            return jsonify({
                'success': False,
                'error': 'Speech recognition service not installed. Please install google-cloud-speech.'
            }), 500
            
        except Exception as speech_error:
            logger.error(f"Speech recognition error: {speech_error}")
            return jsonify({
                'success': False,
                'error': f'Speech recognition failed: {str(speech_error)}'
            }), 500
        
    except Exception as e:
        logger.error(f"Error in transcribe_audio: {e}")
        return jsonify({
            'success': False,
            'error': f'Server error: {str(e)}'
        }), 500



# Meal plan saving removed - using Firebase chat history instead

if __name__ == '__main__':
    port = int(os.getenv('PORT', 8080))  # Use PORT env var (8080 for consistency)
    debug_mode = os.getenv('FLASK_DEBUG', '0') == '1'
    app.run(debug=debug_mode, host='0.0.0.0', port=port)