#!/usr/bin/env python3
"""
Favorites Classification Script
Reads all favorites from database for a household ID, classifies them into categories using LLM,
and writes them back to the database with the appropriate categories.
"""

import os
import sys
import json
import logging
import yaml
import google.generativeai as genai
from firebase_service import FirebaseService

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def load_env_yaml():
    """Load environment variables from env.yaml file"""
    try:
        with open('env.yaml', 'r') as file:
            env_vars = yaml.safe_load(file)
            for key, value in env_vars.items():
                os.environ[key] = str(value)
            logger.info(f"Loaded {len(env_vars)} environment variables from env.yaml")
    except FileNotFoundError:
        logger.warning("env.yaml file not found, using existing environment variables")
    except Exception as e:
        logger.error(f"Error loading env.yaml: {e}")
        sys.exit(1)

class FavoritesClassifier:
    """Classify favorite recipes into categories using LLM"""
    
    def __init__(self):
        # Load environment variables
        load_env_yaml()
        
        # Initialize Firebase
        self.firebase = FirebaseService()
        if not self.firebase.is_available():
            raise Exception("Firebase service is not available")
        
        # Initialize Gemini
        api_key = os.getenv('GEMINI_API_KEY')
        if not api_key:
            raise Exception("GEMINI_API_KEY not found in environment")
        
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-1.5-flash')
        
        logger.info("FavoritesClassifier initialized successfully")
    
    def classify_favorites_batch(self, favorites):
        """Classify a batch of favorites using LLM"""
        if not favorites:
            return {}
        
        # Prepare favorites list for LLM
        favorites_text = []
        for i, favorite in enumerate(favorites):
            name = favorite.get('name', 'Unknown Recipe')
            ingredients = favorite.get('ingredients', [])
            url = favorite.get('url', '')
            
            recipe_info = f"{i+1}. {name}"
            if ingredients:
                recipe_info += f" (ingredients: {', '.join(ingredients[:5])})"  # First 5 ingredients
            if url and any(keyword in url.lower() for keyword in ['breakfast', 'lunch', 'dinner', 'dessert', 'snack', 'appetizer']):
                recipe_info += f" (URL: {url})"
            
            favorites_text.append(recipe_info)
        
        prompt = f"""
You are a recipe categorization expert. Please categorize the following {len(favorites)} recipes into appropriate meal categories.

Recipes to categorize:
{chr(10).join(favorites_text)}

For each recipe, determine the most appropriate category from:
- breakfast
- dinner
- dessert
- snack
- salad

Consider the recipe name, ingredients, and any URL context clues. 

Return your response as a JSON object where each key is the recipe number (1, 2, 3, etc.) and the value is the category:

{{
  "1": "dinner",
  "2": "breakfast", 
  "3": "dessert",
  ...
}}

Only return the JSON object, no additional text.
"""

        try:
            response = self.model.generate_content(prompt)
            response_text = response.text.strip()
            
            # Clean response text (remove markdown formatting if present)
            if response_text.startswith('```json'):
                response_text = response_text.replace('```json', '').replace('```', '').strip()
            elif response_text.startswith('```'):
                response_text = response_text.replace('```', '').strip()
            
            # Parse JSON response
            classifications = json.loads(response_text)
            
            # Convert string keys to integers and validate
            result = {}
            valid_categories = ['breakfast', 'dinner', 'dessert', 'snack', 'salad']
            
            for key, category in classifications.items():
                try:
                    index = int(key) - 1  # Convert to 0-based index
                    # Normalize category to lowercase
                    normalized_category = category.lower().strip()
                    if 0 <= index < len(favorites) and normalized_category in valid_categories:
                        result[index] = normalized_category
                    else:
                        logger.warning(f"Invalid classification for recipe {key}: {category}")
                except (ValueError, TypeError):
                    logger.warning(f"Invalid key in classification: {key}")
            
            return result
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM JSON response: {e}")
            logger.error(f"Response text: {response_text}")
            return {}
        except Exception as e:
            logger.error(f"Error calling LLM for classification: {e}")
            return {}
    
    def classify_household_favorites(self, household_id, batch_size=20, dry_run=False):
        """Classify all favorites for a household and update the database"""
        try:
            logger.info(f"Starting classification for household: {household_id}")
            
            # Get household document
            household_ref = self.firebase.db.collection('households').document(household_id)
            household_doc = household_ref.get()
            
            if not household_doc.exists:
                logger.error(f"Household {household_id} does not exist")
                return False
            
            household_data = household_doc.to_dict()
            favorites = household_data.get('favorites', [])
            
            if not favorites:
                logger.info("No favorites found for this household")
                return True
            
            logger.info(f"Found {len(favorites)} favorites to classify")
            
            # Filter favorites that don't already have categories
            favorites_to_classify = []
            favorites_indices = []
            
            for i, favorite in enumerate(favorites):
                if not favorite.get('category'):
                    favorites_to_classify.append(favorite)
                    favorites_indices.append(i)
                else:
                    logger.debug(f"Recipe '{favorite.get('name')}' already has category: {favorite.get('category')}")
            
            if not favorites_to_classify:
                logger.info("All favorites already have categories")
                return True
            
            logger.info(f"Classifying {len(favorites_to_classify)} favorites without categories")
            
            # Process in batches
            updated_count = 0
            for i in range(0, len(favorites_to_classify), batch_size):
                batch = favorites_to_classify[i:i + batch_size]
                batch_indices = favorites_indices[i:i + batch_size]
                
                logger.info(f"Processing batch {i//batch_size + 1} ({len(batch)} recipes)")
                
                # Classify batch
                classifications = self.classify_favorites_batch(batch)
                
                # Apply classifications
                for j, classification in classifications.items():
                    if j < len(batch):
                        original_index = batch_indices[j]
                        recipe_name = favorites[original_index].get('name', 'Unknown')
                        
                        if dry_run:
                            logger.info(f"[DRY RUN] Would classify '{recipe_name}' as '{classification}'")
                        else:
                            favorites[original_index]['category'] = classification
                            logger.info(f"Classified '{recipe_name}' as '{classification}'")
                        
                        updated_count += 1
                
                # Small delay between batches to avoid rate limiting
                if i + batch_size < len(favorites_to_classify):
                    import time
                    time.sleep(1)
            
            if not dry_run and updated_count > 0:
                # Update database
                logger.info(f"Updating database with {updated_count} classified recipes")
                household_ref.update({'favorites': favorites})
                logger.info("Database updated successfully")
            
            logger.info(f"Classification completed. Updated {updated_count} recipes.")
            return True
            
        except Exception as e:
            logger.error(f"Error classifying household favorites: {e}")
            return False
    
    def print_household_stats(self, household_id):
        """Print statistics about household favorites"""
        try:
            household_ref = self.firebase.db.collection('households').document(household_id)
            household_doc = household_ref.get()
            
            if not household_doc.exists:
                logger.error(f"Household {household_id} does not exist")
                return
            
            household_data = household_doc.to_dict()
            favorites = household_data.get('favorites', [])
            
            print(f"\n📊 Household {household_id} Statistics:")
            print(f"Total favorites: {len(favorites)}")
            
            # Count by category
            category_counts = {}
            uncategorized = 0
            
            for favorite in favorites:
                category = favorite.get('category')
                if category:
                    category_counts[category] = category_counts.get(category, 0) + 1
                else:
                    uncategorized += 1
            
            print(f"Uncategorized: {uncategorized}")
            
            if category_counts:
                print("Categories:")
                for category, count in sorted(category_counts.items()):
                    print(f"  {category}: {count}")
            
            print()
            
        except Exception as e:
            logger.error(f"Error getting household stats: {e}")

def main():
    """Main function"""
    if len(sys.argv) < 2:
        print("Usage: python classify_favorites.py <household_id> [--dry-run] [--stats-only]")
        print("Example: python classify_favorites.py household_31d26c6c")
        print("         python classify_favorites.py household_31d26c6c --dry-run")
        print("         python classify_favorites.py household_31d26c6c --stats-only")
        sys.exit(1)
    
    household_id = sys.argv[1]
    dry_run = '--dry-run' in sys.argv
    stats_only = '--stats-only' in sys.argv
    
    try:
        classifier = FavoritesClassifier()
        
        if stats_only:
            classifier.print_household_stats(household_id)
        else:
            # Print initial stats
            print("📋 Before classification:")
            classifier.print_household_stats(household_id)
            
            if dry_run:
                print("🧪 Running in DRY RUN mode - no changes will be made")
            
            # Classify favorites
            success = classifier.classify_household_favorites(household_id, dry_run=dry_run)
            
            if success:
                if not dry_run:
                    print("\n📋 After classification:")
                    classifier.print_household_stats(household_id)
                print("✅ Classification completed successfully!")
            else:
                print("❌ Classification failed!")
                sys.exit(1)
    
    except Exception as e:
        logger.error(f"Script failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()