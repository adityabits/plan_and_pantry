#!/usr/bin/env python3
"""
URL Recipe Parser Service
Uses LLM to extract recipe content from web pages including Instagram posts
"""

import requests
from bs4 import BeautifulSoup
import json
import re
from urllib.parse import urlparse
import logging
from typing import Dict, Optional
import os
import google.generativeai as genai

logger = logging.getLogger(__name__)

class LLMRecipeParser:
    """Parse recipe content from URLs using LLM for intelligent extraction"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        
        # Initialize Gemini
        api_key = os.getenv('GEMINI_API_KEY')
        if api_key:
            genai.configure(api_key=api_key)
            self.model = genai.GenerativeModel('gemini-1.5-flash')
        else:
            self.model = None
            logger.warning("GEMINI_API_KEY not found - LLM parsing disabled")
    
    def parse_url(self, url: str, user_context: str = None) -> Dict:
        """Parse a URL and extract recipe information using LLM"""
        try:
            # Clean and validate URL
            url = self._clean_url(url)
            if not self._is_valid_url(url):
                return {'error': 'Invalid URL format'}
            
            # Fetch webpage content
            content = self._fetch_webpage_content(url)
            if not content:
                return {'error': 'Failed to fetch webpage content'}
            
            # Use LLM to parse recipe content
            if self.model:
                recipe_data = self._parse_with_llm(content, url, user_context)
                if recipe_data and not recipe_data.get('error'):
                    return recipe_data
            
            # Fallback to basic extraction if LLM fails
            return self._basic_extraction(content, url)
                
        except Exception as e:
            logger.error(f"Error parsing URL {url}: {e}")
            return {'error': f'Failed to parse URL: {str(e)}'}
    
    def parse_from_content(self, content: str, url: str, domain: str = None) -> Dict:
        """Parse recipe from provided content using LLM"""
        try:
            # Clean and validate URL
            url = self._clean_url(url)
            if not self._is_valid_url(url):
                return {'error': 'Invalid URL format'}
            
            if not content or not content.strip():
                return {'error': 'No content provided'}
            
            # Limit content length to avoid token limits
            if len(content) > 8000:
                content = content[:8000] + "\n[Content truncated...]"
            
            # Use LLM to parse recipe content
            if self.model:
                recipe_data = self._parse_with_llm(content, url)
                if recipe_data and not recipe_data.get('error'):
                    return recipe_data
            
            # Fallback to basic extraction if LLM fails
            return self._basic_extraction(content, url)
                
        except Exception as e:
            logger.error(f"Error parsing content from {url}: {e}")
            return {'error': f'Failed to parse content: {str(e)}'}
    
    def _clean_url(self, url: str) -> str:
        """Clean and normalize URL"""
        url = url.strip()
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        return url
    
    def _is_valid_url(self, url: str) -> bool:
        """Validate URL format"""
        try:
            result = urlparse(url)
            return all([result.scheme, result.netloc])
        except:
            return False
    
    def _fetch_webpage_content(self, url: str) -> Optional[str]:
        """Fetch and extract text content from webpage"""
        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            
            # Get text content
            text = soup.get_text()
            
            # Clean up text
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text = '\n'.join(chunk for chunk in chunks if chunk)
            
            # Limit text length to avoid token limits (keep first 8000 chars)
            if len(text) > 8000:
                text = text[:8000] + "\n[Content truncated...]"
            
            return text
            
        except Exception as e:
            logger.error(f"Error fetching webpage content from {url}: {e}")
            return None
    
    def _parse_with_llm(self, content: str, url: str, user_context: str = None) -> Dict:
        """Use LLM to extract recipe information from webpage content"""
        try:
            domain = urlparse(url).netloc.lower()
            is_instagram = 'instagram.com' in domain
            logger.debug(content)
            # Build the prompt with user context if provided
            context_section = ""
            if user_context and user_context.strip():
                context_section = f"""
User Context: The user provided additional information about this recipe:
{user_context.strip()}

IMPORTANT: Use the user's context to enhance the recipe information. If the user mentioned ingredients, recipe name, or category, prioritize their information over what's extracted from the webpage.
"""
            
            prompt = f"""
You are a recipe extraction expert. Analyze the following webpage content and extract recipe information.

URL: {url}
Content Type: {"Instagram Post" if is_instagram else "Recipe Website"}
{context_section}
Webpage Content:
{content}

Please extract the following information and return it as a JSON object:
- name: Recipe name (string, max 100 characters)
- ingredients: List of ingredients (array of strings, max 20 items)
- instructions: List of cooking steps (array of strings, max 15 items, only if clearly available)
- description: Brief description (string, max 200 characters)
- category: Recipe category (string, one of: "breakfast", "dinner", "dessert", "snack", "salad", or null if unclear)

Rules:
1. If this is an Instagram post, focus on extracting recipe info from the post caption/description
2. If user context is provided, prioritize the user's information (name, ingredients, category) over webpage content
3. If no clear recipe is found, return {{"error": "No recipe content found"}}
4. Keep ingredient names concise and clear
5. Only include instructions if they are clearly step-by-step cooking directions
6. Return valid JSON only, no additional text

Extract the recipe information now:
"""

            response = self.model.generate_content(prompt)
            response_text = response.text.strip()
            
            # Try to parse JSON response
            try:
                # Clean response text (remove markdown formatting if present)
                if response_text.startswith('```json'):
                    response_text = response_text.replace('```json', '').replace('```', '').strip()
                elif response_text.startswith('```'):
                    response_text = response_text.replace('```', '').strip()
                
                recipe_data = json.loads(response_text)
                
                # Add metadata
                recipe_data['url'] = url
                recipe_data['source'] = 'Instagram' if is_instagram else urlparse(url).netloc
                recipe_data['parsed_by'] = 'LLM'
                
                return recipe_data
                
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse LLM JSON response: {e}")
                logger.error(f"Response text: {response_text}")
                return {'error': 'Failed to parse LLM response'}
                
        except Exception as e:
            logger.error(f"Error using LLM to parse content: {e}")
            return {'error': f'LLM parsing failed: {str(e)}'}
    
    def _basic_extraction(self, content: str, url: str) -> Dict:
        """Basic fallback extraction without LLM"""
        try:
            lines = content.split('\n')
            
            # Try to find a title (first substantial line)
            name = "Recipe from " + urlparse(url).netloc
            for line in lines[:10]:
                if len(line.strip()) > 10 and not line.strip().startswith(('http', 'www')):
                    name = line.strip()[:100]
                    break
            
            # Try to extract ingredients by looking for common patterns
            ingredients = []
            ingredient_patterns = [
                r'\b\d+(?:\.\d+)?\s*(?:cup|cups|tbsp|tsp|tablespoon|tablespoons|teaspoon|teaspoons|lb|lbs|oz|pound|pounds|ounce|ounces|gram|grams|kg|ml|liter|liters)\s+[^,\n.!?]{3,40}',
                r'\b(?:cup|cups|tbsp|tsp|tablespoon|tablespoons|teaspoon|teaspoons|lb|lbs|oz|pound|pounds|ounce|ounces|gram|grams|kg|ml|liter|liters)\s+[^,\n.!?]{3,40}'
            ]
            
            for pattern in ingredient_patterns:
                matches = re.findall(pattern, content, re.IGNORECASE)
                for match in matches[:10]:  # Limit to 10
                    clean_ingredient = match.strip()
                    if len(clean_ingredient) > 3 and clean_ingredient not in ingredients:
                        ingredients.append(clean_ingredient)
            
            return {
                'name': name,
                'url': url,
                'source': urlparse(url).netloc,
                'ingredients': ingredients,
                'instructions': [],
                'description': content[:200] + "..." if len(content) > 200 else content,
                'parsed_by': 'basic'
            }
            
        except Exception as e:
            logger.error(f"Error in basic extraction: {e}")
            return {'error': f'Basic extraction failed: {str(e)}'}


def parse_recipe_url(url: str, user_context: str = None) -> Dict:
    """Convenience function to parse a recipe URL"""
    parser = LLMRecipeParser()
    return parser.parse_url(url, user_context)


def parse_recipe_from_content(content: str, url: str, domain: str = None) -> Dict:
    """Convenience function to parse recipe from provided content"""
    parser = LLMRecipeParser()
    return parser.parse_from_content(content, url, domain)


if __name__ == "__main__":
    # Test the parser
    test_urls = [
        "https://www.allrecipes.com/recipe/213742/cheesy-chicken-broccoli-casserole/",
        "https://www.instagram.com/p/CXXXExample/"  # Example Instagram URL
    ]
    
    parser = LLMRecipeParser()
    for url in test_urls:
        print(f"\nTesting: {url}")
        result = parser.parse_url(url)
        print(f"Result: {result}")