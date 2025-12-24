// Popup JavaScript for web-based OAuth flow
(function() {
    'use strict';
    
    // Configuration
    const CONFIG = {
        BACKEND_URL: 'https://planandpantry.com', // Change this to your deployed backend URL
    };
    
    // DOM elements
    const elements = {
        status: document.getElementById('status'),
        loginSection: document.getElementById('loginSection'),
        mainSection: document.getElementById('mainSection'),
        successSection: document.getElementById('successSection'),
        
        loginButton: document.getElementById('loginButton'),
        logoutButton: document.getElementById('logoutButton'),
        extractButton: document.getElementById('extractButton'),
        viewFavoritesButton: document.getElementById('viewFavoritesButton'),
        tryAnotherButton: document.getElementById('tryAnotherButton'),
        
        userInfo: document.getElementById('userInfo'),
        userName: document.getElementById('userName'),
        userEmail: document.getElementById('userEmail'),
        userAvatar: document.getElementById('userAvatar'),
        
        recipeName: document.getElementById('recipeName'),
        recipeDetails: document.getElementById('recipeDetails'),
        recipeCategory: document.getElementById('recipeCategory')
    };
    
    // Current user data
    let currentUser = null;
    let authWindow = null;
    
    // Initialize popup
    async function init() {
        await checkAuthStatus();
        bindEvents();
        setupMessageListener();
    }
    
    // Setup message listener for OAuth responses
    function setupMessageListener() {
        window.addEventListener('message', handleOAuthMessage);
    }
    
    // Handle OAuth messages from auth window
    function handleOAuthMessage(event) {
        // Validate message origin and type
        if (event.data && 
            event.data.type === 'PLAN_AND_PANTRY_OAUTH_SUCCESS' && 
            event.data.source === 'planandpantry-oauth') {
            
            console.log('Received OAuth success message');
            
            // Close auth window if still open
            if (authWindow && !authWindow.closed) {
                authWindow.close();
            }
            
            // Check authentication status
            setTimeout(checkAuthStatus, 1000);
        } else if (event.data && 
                   event.data.type === 'PLAN_AND_PANTRY_OAUTH_ERROR' && 
                   event.data.source === 'planandpantry-oauth') {
            
            console.log('Received OAuth error message:', event.data.error);
            
            // Close auth window if still open
            if (authWindow && !authWindow.closed) {
                authWindow.close();
            }
            
            showStatus(`Login failed: ${event.data.error}`, 'error');
            elements.loginButton.disabled = false;
        }
    }
    
    // Check if user is authenticated
    async function checkAuthStatus() {
        try {
            showStatus('Checking authentication...', 'loading');
            
            const response = await fetch(`${CONFIG.BACKEND_URL}/api/extension-token`, {
                method: 'GET',
                credentials: 'include', // Important: include cookies for session
                headers: {
                    'Content-Type': 'application/json'
                }
            });
            
            if (response.ok) {
                const userInfo = await response.json();
                if (userInfo.authenticated) {
                    currentUser = userInfo;
                    showMainSection();
                    hideStatus();
                    return;
                }
            }
        } catch (error) {
            console.log('Auth check failed:', error);
        }
        
        currentUser = null;
        showLoginSection();
        hideStatus();
    }
    
    // Bind event listeners
    function bindEvents() {
        elements.loginButton.addEventListener('click', handleLogin);
        elements.logoutButton.addEventListener('click', handleLogout);
        elements.extractButton.addEventListener('click', handleExtractRecipe);
        elements.viewFavoritesButton.addEventListener('click', handleViewFavorites);
        elements.tryAnotherButton.addEventListener('click', handleTryAnother);
    }
    
    // Handle Google login via web flow
    async function handleLogin() {
        try {
            showStatus('Opening sign-in page...', 'loading');
            elements.loginButton.disabled = true;
            
            // Open OAuth flow in new tab
            const authUrl = `${CONFIG.BACKEND_URL}/extension-auth`;
            authWindow = window.open(authUrl, 'oauth', 'width=500,height=600,scrollbars=yes,resizable=yes');
            
            if (!authWindow) {
                throw new Error('Popup blocked. Please allow popups for this extension.');
            }
            
            // Monitor auth window
            const checkClosed = setInterval(() => {
                if (authWindow.closed) {
                    clearInterval(checkClosed);
                    elements.loginButton.disabled = false;
                    
                    // Check if auth was successful
                    setTimeout(() => {
                        if (!currentUser) {
                            showStatus('Sign-in was cancelled or failed', 'error');
                        }
                    }, 1000);
                }
            }, 1000);
            
            showStatus('Please complete sign-in in the new tab', 'info');
            
        } catch (error) {
            console.error('Login failed:', error);
            showStatus(`Login failed: ${error.message}`, 'error');
            elements.loginButton.disabled = false;
        }
    }
    
    // Handle logout
    async function handleLogout() {
        try {
            // Clear local state
            currentUser = null;
            
            // Note: We don't need to call a logout endpoint since the user
            // can just close their browser to end the session
            showLoginSection();
            showStatus('Signed out successfully', 'info');
            
        } catch (error) {
            console.error('Logout failed:', error);
            showStatus('Logout failed', 'error');
        }
    }
    
    // Handle recipe extraction
    async function handleExtractRecipe() {
        try {
            showStatus('Extracting recipe...', 'loading');
            elements.extractButton.disabled = true;
            elements.extractButton.innerHTML = '<div class="loading-spinner"></div><span>Analyzing page...</span>';
            
            // Get current tab
            const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
            
            // Check if we can access this tab
            if (!tab.url || tab.url.startsWith('chrome://') || tab.url.startsWith('chrome-extension://') || tab.url.startsWith('edge://') || tab.url.startsWith('about:')) {
                throw new Error('Cannot extract recipes from browser pages. Please navigate to a recipe website.');
            }
            
            // Try to inject content script if needed
            try {
                await chrome.scripting.executeScript({
                    target: { tabId: tab.id },
                    files: ['content.js']
                });
            } catch (injectionError) {
                // Content script might already be injected, continue
                console.log('Content script injection failed (might already be present):', injectionError);
            }
            
            // Extract content from page
            let extractedData;
            try {
                extractedData = await chrome.tabs.sendMessage(tab.id, { action: 'extractContent' });
            } catch (messageError) {
                throw new Error('Cannot access this page. Please refresh the page and try again, or make sure you\'re on a recipe website.');
            }
            
            if (!extractedData || !extractedData.success) {
                throw new Error(extractedData?.error || 'Failed to extract page content');
            }
            
            // Send to backend
            const response = await fetch(`${CONFIG.BACKEND_URL}/api/extract-recipe`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                credentials: 'include', // Important: include cookies for session
                body: JSON.stringify({
                    url: extractedData.data.url,
                    title: extractedData.data.title,
                    content: extractedData.data.content,
                    domain: extractedData.data.domain
                })
            });
            
            const result = await response.json();
            
            if (result.success) {
                showSuccessSection(result.recipe, result.message);
            } else {
                throw new Error(result.error || 'Failed to extract recipe');
            }
            
        } catch (error) {
            console.error('Recipe extraction failed:', error);
            showStatus(`Error: ${error.message}`, 'error');
            elements.extractButton.disabled = false;
            elements.extractButton.innerHTML = '<span>🔍 Save Recipe from This Page</span>';
        }
    }
    
    // Handle view favorites
    function handleViewFavorites() {
        chrome.tabs.create({ url: CONFIG.BACKEND_URL });
    }
    
    // Handle try another
    function handleTryAnother() {
        showMainSection();
        elements.extractButton.disabled = false;
        elements.extractButton.innerHTML = '<span>🔍 Save Recipe from This Page</span>';
    }
    
    // Show login section
    function showLoginSection() {
        hideAllSections();
        elements.loginSection.classList.remove('hidden');
    }
    
    // Show main section
    function showMainSection() {
        hideAllSections();
        elements.mainSection.classList.remove('hidden');
        
        if (currentUser) {
            elements.userName.textContent = currentUser.name || 'User';
            elements.userEmail.textContent = currentUser.email || '';
            if (currentUser.picture) {
                elements.userAvatar.src = currentUser.picture;
            }
        }
    }
    
    // Show success section
    function showSuccessSection(recipe, message) {
        hideAllSections();
        elements.successSection.classList.remove('hidden');
        
        if (recipe) {
            elements.recipeName.textContent = recipe.name || 'Recipe Saved!';
            
            let details = '';
            if (recipe.ingredients_count) {
                details += `${recipe.ingredients_count} ingredients`;
            }
            elements.recipeDetails.textContent = details;
            
            if (recipe.category) {
                elements.recipeCategory.textContent = recipe.category.charAt(0).toUpperCase() + recipe.category.slice(1);
                elements.recipeCategory.classList.remove('hidden');
            } else {
                elements.recipeCategory.classList.add('hidden');
            }
        }
        
        showStatus(message || 'Recipe saved successfully!', 'success');
    }
    
    // Hide all sections
    function hideAllSections() {
        elements.loginSection.classList.add('hidden');
        elements.mainSection.classList.add('hidden');
        elements.successSection.classList.add('hidden');
    }
    
    // Show status message
    function showStatus(message, type) {
        elements.status.textContent = message;
        elements.status.className = `status ${type}`;
        elements.status.classList.remove('hidden');
        
        // Auto-hide after 3 seconds for success/info messages
        if (type === 'success' || type === 'info') {
            setTimeout(() => {
                elements.status.classList.add('hidden');
            }, 3000);
        }
    }
    
    // Hide status
    function hideStatus() {
        elements.status.classList.add('hidden');
    }
    
    // Initialize when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    
})();