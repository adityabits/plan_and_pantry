"""
Firebase Service for Meal Planner
Handles all Firebase Firestore operations for user data
"""

import os
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any
import firebase_admin
from firebase_admin import credentials, firestore
import base64

logger = logging.getLogger(__name__)

class FirebaseService:
    def __init__(self):
        """Initialize Firebase connection"""
        try:
            # Initialize Firebase if not already done
            if not firebase_admin._apps:
                # Get Firebase credentials from environment
                firebase_creds = os.getenv('FIREBASE_CREDENTIALS_JSON')
                
                if not firebase_creds:
                    raise ValueError("FIREBASE_CREDENTIALS_JSON not found in environment variables")
                
                # Decode base64 if needed
                try:
                    if firebase_creds.startswith(('eyJ', 'ewo', 'ew0')):
                        creds_data = base64.b64decode(firebase_creds).decode('utf-8')
                    else:
                        creds_data = firebase_creds
                    
                    creds_dict = json.loads(creds_data)
                    cred = credentials.Certificate(creds_dict)
                    firebase_admin.initialize_app(cred)
                    logger.info("Firebase initialized successfully")
                    
                except Exception as e:
                    logger.error(f"Failed to parse Firebase credentials: {e}")
                    raise
            
            self.db = firestore.client()
            
        except Exception as e:
            logger.error(f"Failed to initialize Firebase: {e}")
            self.db = None
    
    def is_available(self) -> bool:
        """Check if Firebase is available"""
        return self.db is not None
    
    def get_user_household_id(self, user_id: str) -> str:
        """Get household ID for a user from the users table"""
        try:
            user_ref = self.db.collection('users').document(user_id)
            user_doc = user_ref.get()
            
            if user_doc.exists:
                user_data = user_doc.to_dict()
                household_id = user_data.get('household_id')
                if household_id:
                    return household_id
            
            # This shouldn't happen if create_user_profile was called first
            logger.warning(f"No household ID found for user {user_id}")
            return None
            
        except Exception as e:
            logger.error(f"Error getting household ID for user {user_id}: {e}")
            return None
    
    def create_user_profile(self, user_id: str, email: str) -> None:
        """Create a new user profile and household"""
        try:
            # Generate unique household ID
            household_id = f"household_{str(uuid.uuid4())[:8]}"
            
            # Create user profile with household mapping
            user_ref = self.db.collection('users').document(user_id)
            user_ref.set({
                'email': email,
                'household_id': household_id,
                'created_at': firestore.SERVER_TIMESTAMP
            })
            
            # Create household data
            household_ref = self.db.collection('households').document(household_id)
            household_ref.set({
                'favorites': [],
                'ingredients': [],
                'preferences': [],
                'created_at': firestore.SERVER_TIMESTAMP,
                'created_by': email
            })
            
            logger.info(f"Created user profile for {email} with household {household_id}")
        except Exception as e:
            logger.error(f"Failed to create user profile: {e}")
            raise
    
    def get_user_data(self, user_id: str) -> Dict[str, Any]:
        """Get all household data for the user"""
        try:
            # Get user's household ID
            household_id = self.get_user_household_id(user_id)
            if not household_id:
                return {
                    'favorites': [],
                    'ingredients': [],
                    'preferences': []
                }
            
            # Get household data
            household_ref = self.db.collection('households').document(household_id)
            household_doc = household_ref.get()
            
            if household_doc.exists:
                data = household_doc.to_dict()
                return {
                    'favorites': data.get('favorites', []),
                    'ingredients': data.get('ingredients', []),
                    'preferences': data.get('preferences', [])
                }
            else:
                # Household doesn't exist, return empty data
                return {
                    'favorites': [],
                    'ingredients': [],
                    'preferences': []
                }
                
        except Exception as e:
            logger.error(f"Failed to get user data: {e}")
            return {
                'favorites': [],
                'ingredients': [],
                'preferences': []
            }
    
    def get_user_favorites(self, user_id: str) -> List[dict]:
        """Get household's favorite recipes"""
        user_data = self.get_user_data(user_id)
        return user_data['favorites']
    
    def get_user_ingredients(self, user_id: str) -> List[str]:
        """Get household's ingredients"""
        user_data = self.get_user_data(user_id)
        return user_data['ingredients']
    
    
    def get_user_preferences(self, user_id: str) -> List[str]:
        """Get household's preferences"""
        user_data = self.get_user_data(user_id)
        return user_data['preferences']
    
    def update_user_favorites(self, user_id: str, favorites: List[dict]) -> None:
        """Update household's favorite recipes (limited to 500 most recent)"""
        try:
            # Get user's household ID
            household_id = self.get_user_household_id(user_id)
            if not household_id:
                logger.error(f"No household ID found for user {user_id}")
                return
            
            # Limit to 500 most recent favorites
            limited_favorites = favorites[-500:] if len(favorites) > 500 else favorites
            
            household_ref = self.db.collection('households').document(household_id)
            household_ref.update({'favorites': limited_favorites})
            
            if len(favorites) > 500:
                logger.info(f"Updated favorites for household {household_id} (trimmed from {len(favorites)} to 500)")
            else:
                logger.info(f"Updated favorites for household {household_id}")
        except Exception as e:
            logger.error(f"Failed to update favorites: {e}")
            raise
    
    def update_user_ingredients(self, user_id: str, ingredients: List[str]) -> None:
        """Update household's ingredients (limited to 500 most recent)"""
        try:
            # Get user's household ID
            household_id = self.get_user_household_id(user_id)
            if not household_id:
                logger.error(f"No household ID found for user {user_id}")
                return
            
            # Limit to 500 most recent ingredients
            limited_ingredients = ingredients[-500:] if len(ingredients) > 500 else ingredients
            
            household_ref = self.db.collection('households').document(household_id)
            household_ref.update({'ingredients': limited_ingredients})
            
            if len(ingredients) > 500:
                logger.info(f"Updated ingredients for household {household_id} (trimmed from {len(ingredients)} to 500)")
            else:
                logger.info(f"Updated ingredients for household {household_id}")
        except Exception as e:
            logger.error(f"Failed to update ingredients: {e}")
            raise
    
    
    def update_user_preferences(self, user_id: str, preferences: List[str]) -> None:
        """Update household's preferences"""
        try:
            # Get user's household ID
            household_id = self.get_user_household_id(user_id)
            if not household_id:
                logger.error(f"No household ID found for user {user_id}")
                return
            
            household_ref = self.db.collection('households').document(household_id)
            household_ref.update({'preferences': preferences})
            logger.info(f"Updated preferences for household {household_id}")
        except Exception as e:
            logger.error(f"Failed to update preferences: {e}")
            raise
    
    def add_chat_message(self, user_id: str, user_message: str, assistant_response: str) -> str:
        """Add a chat message to household's history"""
        try:
            # Get user's household ID
            household_id = self.get_user_household_id(user_id)
            if not household_id:
                logger.error(f"No household ID found for user {user_id}")
                return None
            
            chat_ref = self.db.collection('households').document(household_id).collection('chat_history')
            message_ref = chat_ref.add({
                'user_message': user_message,
                'assistant_response': assistant_response,
                'timestamp': firestore.SERVER_TIMESTAMP,
                'user_id': user_id  # Track which user in the household sent the message
            })
            message_id = message_ref[1].id
            logger.info(f"Added chat message for household {household_id}")
            return message_id
        except Exception as e:
            logger.error(f"Failed to add chat message: {e}")
            raise
    
    def get_chat_history(self, user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Get household's recent chat history"""
        try:
            # Get user's household ID
            household_id = self.get_user_household_id(user_id)
            if not household_id:
                return []
            
            chat_ref = (self.db.collection('households')
                       .document(household_id)
                       .collection('chat_history')
                       .order_by('timestamp', direction=firestore.Query.DESCENDING)
                       .limit(limit))
            
            messages = []
            for doc in chat_ref.stream():
                data = doc.to_dict()
                messages.append({
                    'user': data.get('user_message', ''),
                    'assistant': data.get('assistant_response', ''),
                    'timestamp': data.get('timestamp')
                })
            
            # Return in chronological order (oldest first)
            return list(reversed(messages))
            
        except Exception as e:
            logger.error(f"Failed to get chat history: {e}")
            return []
    
    def clear_chat_history(self, user_id: str) -> None:
        """Clear household's chat history"""
        try:
            # Get user's household ID
            household_id = self.get_user_household_id(user_id)
            if not household_id:
                logger.error(f"No household ID found for user {user_id}")
                return
            
            chat_ref = self.db.collection('households').document(household_id).collection('chat_history')
            
            # Delete all messages in batches
            batch = self.db.batch()
            docs = chat_ref.stream()
            for doc in docs:
                batch.delete(doc.reference)
            batch.commit()
            
            logger.info(f"Cleared chat history for household {household_id}")
        except Exception as e:
            logger.error(f"Failed to clear chat history: {e}")
            raise
    
    def cleanup_chat_history(self, user_id: str) -> None:
        """Clean up household's chat history to keep only last 10 turns and delete messages older than 24 hours"""
        try:
            # Get user's household ID
            household_id = self.get_user_household_id(user_id)
            if not household_id:
                logger.error(f"No household ID found for user {user_id}")
                return
            
            chat_ref = self.db.collection('households').document(household_id).collection('chat_history')
            
            # Get all messages ordered by timestamp (newest first)
            messages_query = chat_ref.order_by('timestamp', direction=firestore.Query.DESCENDING)
            messages = list(messages_query.stream())
            
            # Calculate 24 hours ago
            cutoff_time = datetime.now() - timedelta(hours=24)
            
            batch = self.db.batch()
            deleted_count = 0
            
            for i, doc in enumerate(messages):
                should_delete = False
                data = doc.to_dict()
                
                # Delete if older than 24 hours
                if data.get('timestamp'):
                    # Convert Firestore timestamp to datetime
                    msg_time = data['timestamp']
                    if hasattr(msg_time, 'seconds'):  # Firestore timestamp object
                        msg_datetime = datetime.fromtimestamp(msg_time.seconds)
                    else:
                        msg_datetime = msg_time
                    
                    if msg_datetime < cutoff_time:
                        should_delete = True
                        logger.debug(f"Deleting message {i} (older than 24h): {msg_datetime}")
                
                # Delete if beyond 10 most recent messages
                if i >= 10:
                    should_delete = True
                    logger.debug(f"Deleting message {i} (beyond 10 most recent)")
                
                if should_delete:
                    batch.delete(doc.reference)
                    deleted_count += 1
            
            if deleted_count > 0:
                batch.commit()
                logger.info(f"Cleaned up {deleted_count} chat messages for household {household_id}")
            else:
                logger.debug(f"No chat cleanup needed for household {household_id}")
                
        except Exception as e:
            logger.error(f"Failed to cleanup chat history: {e}")
            # Don't raise - this is a maintenance operation