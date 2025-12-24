#!/usr/bin/env python3
"""
Google Sheets to Firebase Import Script
Imports recipe data from a Google Sheet to a specific Firebase household
"""

import os
import sys
import json
import requests
import re
from firebase_service import FirebaseService
import logging
import yaml

# Load environment variables from env.yaml file
def load_env_yaml():
    try:
        with open('env.yaml', 'r') as file:
            env_vars = yaml.safe_load(file)
            for key, value in env_vars.items():
                os.environ[key] = str(value)
            print(f"Loaded {len(env_vars)} environment variables from env.yaml")
    except FileNotFoundError:
        print("env.yaml file not found, using existing environment variables")
    except Exception as e:
        print(f"Error loading env.yaml: {e}")

# Load environment
load_env_yaml()

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def extract_sheet_id_and_gid(url):
    """Extract sheet ID and GID from Google Sheets URL"""
    # Extract sheet ID
    sheet_id_match = re.search(r'/spreadsheets/d/([a-zA-Z0-9-_]+)', url)
    if not sheet_id_match:
        raise ValueError("Could not extract sheet ID from URL")
    sheet_id = sheet_id_match.group(1)
    
    # Extract GID (defaults to 0 if not found)
    gid_match = re.search(r'[#&]gid=([0-9]+)', url)
    gid = gid_match.group(1) if gid_match else '0'
    
    return sheet_id, gid

def fetch_sheet_data_from_url(sheet_url):
    """Fetch data from Google Sheet as CSV using URL"""
    try:
        sheet_id, gid = extract_sheet_id_and_gid(sheet_url)
        
        # Convert to CSV export URL
        csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
        
        logger.info(f"Fetching data from: {csv_url}")
        
        response = requests.get(csv_url)
        response.raise_for_status()
        
        # Parse CSV data
        import csv
        import io
        
        csv_data = response.text
        reader = csv.DictReader(io.StringIO(csv_data))
        
        return list(reader)
        
    except Exception as e:
        logger.error(f"Error fetching sheet data from URL {sheet_url}: {e}")
        raise

def parse_ingredients(ingredients_str):
    """Parse ingredients string into a list"""
    if not ingredients_str or ingredients_str.strip() == '':
        return []
    
    # Split by common delimiters and clean up
    ingredients = []
    for delimiter in [',', ';', '\n', '|']:
        if delimiter in ingredients_str:
            ingredients = [ing.strip() for ing in ingredients_str.split(delimiter)]
            break
    else:
        # No delimiter found, treat as single ingredient
        ingredients = [ingredients_str.strip()]
    
    # Filter out empty ingredients
    return [ing for ing in ingredients if ing]

def format_favorites_data(sheet_data):
    """Format sheet data into favorites structure"""
    favorites = []
    
    for row in sheet_data:
        # Get values, handling different possible column names
        name = (row.get('name') or row.get('Name') or 
                row.get('recipe') or row.get('Recipe') or '').strip()
        
        url = (row.get('link') or row.get('Link') or 
               row.get('url') or row.get('URL') or '').strip()
        
        ingredients_str = (row.get('ingredients') or row.get('Ingredients') or 
                          row.get('ingredient') or row.get('Ingredient') or '').strip()
        
        # Skip rows without name
        if not name:
            continue
            
        favorite = {'name': name}
        
        # Add URL if provided
        if url:
            favorite['url'] = url
            
        # Parse and add ingredients if provided
        ingredients = parse_ingredients(ingredients_str)
        if ingredients:
            favorite['ingredients'] = ingredients
            
        favorites.append(favorite)
        logger.info(f"Parsed recipe: {name} with {len(ingredients)} ingredients")
    
    return favorites

def format_ingredients_data(sheet_data):
    """Format sheet data into ingredients list"""
    ingredients = []
    
    for row in sheet_data:
        logger.debug(f"Processing row: {row}")
        
        # Get ingredient name, handling different possible column names
        ingredient = None
        for key in row.keys():
            value = row.get(key, '').strip()
            if value:  # Take the first non-empty value
                ingredient = value
                logger.debug(f"Found ingredient '{ingredient}' in column '{key}'")
                break
        
        # Skip rows without ingredient name
        if not ingredient:
            logger.debug("Skipping empty row")
            continue
            
        ingredients.append(ingredient)
        logger.info(f"Parsed ingredient: {ingredient}")
    
    return ingredients

def import_favorites_to_household(household_id, favorites_data):
    """Import favorites data to specific household in Firebase"""
    try:
        firebase = FirebaseService()
        
        if not firebase.is_available():
            raise Exception("Firebase service is not available")
        
        # Get current household data
        household_ref = firebase.db.collection('households').document(household_id)
        household_doc = household_ref.get()
        
        if not household_doc.exists:
            logger.warning(f"Household {household_id} does not exist, creating it")
            household_ref.set({
                'favorites': [],
                'ingredients': [],
                'preferences': [],
                'created_at': firebase.db.SERVER_TIMESTAMP,
                'created_by': 'import_script'
            })
        
        # Get existing favorites to avoid duplicates
        existing_data = household_doc.to_dict() if household_doc.exists else {}
        existing_favorites = existing_data.get('favorites', [])
        existing_names = [f['name'].lower().strip() for f in existing_favorites]
        
        # Add new favorites (avoid duplicates)
        new_favorites = []
        for favorite in favorites_data:
            name = favorite['name'].lower().strip()
            if name not in existing_names:
                new_favorites.append(favorite)
                existing_names.append(name)
            else:
                logger.info(f"Skipping duplicate recipe: {favorite['name']}")
        
        if new_favorites:
            all_favorites = existing_favorites + new_favorites
            
            # Apply 500 item limit
            if len(all_favorites) > 500:
                all_favorites = all_favorites[-500:]
                logger.warning(f"Trimmed favorites list to 500 items")
            
            household_ref.update({'favorites': all_favorites})
            logger.info(f"Successfully added {len(new_favorites)} new recipes to household {household_id}")
        else:
            logger.info("No new recipes to add (all were duplicates)")
            
        return len(new_favorites)
        
    except Exception as e:
        logger.error(f"Error importing favorites to household: {e}")
        raise

def import_ingredients_to_household(household_id, ingredients_data):
    """Import ingredients data to specific household in Firebase"""
    try:
        firebase = FirebaseService()
        
        if not firebase.is_available():
            raise Exception("Firebase service is not available")
        
        # Get current household data
        household_ref = firebase.db.collection('households').document(household_id)
        household_doc = household_ref.get()
        
        if not household_doc.exists:
            logger.warning(f"Household {household_id} does not exist, creating it")
            household_ref.set({
                'favorites': [],
                'ingredients': [],
                'preferences': [],
                'created_at': firebase.db.SERVER_TIMESTAMP,
                'created_by': 'import_script'
            })
        
        # Get existing ingredients to avoid duplicates
        existing_data = household_doc.to_dict() if household_doc.exists else {}
        existing_ingredients = existing_data.get('ingredients', [])
        existing_ingredients_lower = [ing.lower().strip() for ing in existing_ingredients]
        
        # Add new ingredients (avoid duplicates)
        new_ingredients = []
        for ingredient in ingredients_data:
            ingredient_lower = ingredient.lower().strip()
            if ingredient_lower not in existing_ingredients_lower:
                new_ingredients.append(ingredient)
                existing_ingredients_lower.append(ingredient_lower)
            else:
                logger.info(f"Skipping duplicate ingredient: {ingredient}")
        
        if new_ingredients:
            all_ingredients = existing_ingredients + new_ingredients
            
            # Apply 500 item limit
            if len(all_ingredients) > 500:
                all_ingredients = all_ingredients[-500:]
                logger.warning(f"Trimmed ingredients list to 500 items")
            
            household_ref.update({'ingredients': all_ingredients})
            logger.info(f"Successfully added {len(new_ingredients)} new ingredients to household {household_id}")
        else:
            logger.info("No new ingredients to add (all were duplicates)")
            
        return len(new_ingredients)
        
    except Exception as e:
        logger.error(f"Error importing ingredients to household: {e}")
        raise

def main():
    """Main import function"""
    # Configuration from environment variables
    FAVORITES_URL = os.getenv('FAVORITES_URL')
    INGREDIENTS_URL = os.getenv('INGREDIENTS_URL')
    HOUSEHOLD_ID = os.getenv('HOUSEHOLD_ID')
    
    if not HOUSEHOLD_ID:
        logger.error("HOUSEHOLD_ID not found in env.yaml")
        sys.exit(1)
    
    if not FAVORITES_URL:
        logger.error("FAVORITES_URL not found in env.yaml")
        sys.exit(1)
        
    if not INGREDIENTS_URL:
        logger.error("INGREDIENTS_URL not found in env.yaml")
        sys.exit(1)
    
    logger.info(f"Target Household: {HOUSEHOLD_ID}")
    logger.info(f"Favorites URL: {FAVORITES_URL}")
    logger.info(f"Ingredients URL: {INGREDIENTS_URL}")
    
    try:
        logger.info("Starting Google Sheets import process...")
        
        # Import favorites
        logger.info("Fetching favorites from Google Sheet...")
        favorites_sheet_data = fetch_sheet_data_from_url(FAVORITES_URL)
        logger.info(f"Found {len(favorites_sheet_data)} rows in favorites sheet")
        
        # Format data for Firebase
        logger.info("Formatting favorites data for Firebase...")
        favorites_data = format_favorites_data(favorites_sheet_data)
        logger.info(f"Formatted {len(favorites_data)} valid recipes")
        
        # Import to Firebase household
        logger.info(f"Importing favorites to household {HOUSEHOLD_ID}...")
        favorites_imported = import_favorites_to_household(HOUSEHOLD_ID, favorites_data)
        
        # Import ingredients
        logger.info("Fetching ingredients from Google Sheet...")
        ingredients_sheet_data = fetch_sheet_data_from_url(INGREDIENTS_URL)
        logger.info(f"Found {len(ingredients_sheet_data)} rows in ingredients sheet")
        
        # Format data for Firebase
        logger.info("Formatting ingredients data for Firebase...")
        ingredients_data = format_ingredients_data(ingredients_sheet_data)
        logger.info(f"Formatted {len(ingredients_data)} valid ingredients")
        
        # Import to Firebase household
        logger.info(f"Importing ingredients to household {HOUSEHOLD_ID}...")
        ingredients_imported = import_ingredients_to_household(HOUSEHOLD_ID, ingredients_data)
        
        logger.info(f"✅ Import completed successfully!")
        logger.info(f"   - Imported {favorites_imported} new recipes")
        logger.info(f"   - Imported {ingredients_imported} new ingredients")
        
        # Print sample of imported data
        if favorites_imported > 0:
            logger.info("\nSample of imported recipes:")
            for i, recipe in enumerate(favorites_data[:3]):
                ingredients_info = f" ({len(recipe.get('ingredients', []))} ingredients)" if recipe.get('ingredients') else " (no ingredients)"
                url_info = " 🔗" if recipe.get('url') else ""
                logger.info(f"   {i+1}. {recipe['name']}{ingredients_info}{url_info}")
        
        if ingredients_imported > 0:
            logger.info("\nSample of imported ingredients:")
            for i, ingredient in enumerate(ingredients_data[:5]):
                logger.info(f"   {i+1}. {ingredient}")
        
    except Exception as e:
        logger.error(f"❌ Import failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()