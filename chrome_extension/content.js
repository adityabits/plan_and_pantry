// Content script to extract page content
(function() {
    'use strict';
    
    // Function to extract page content
    function extractPageContent() {
        // Remove script and style elements
        const scripts = document.querySelectorAll('script, style, noscript');
        scripts.forEach(el => el.remove());
        
        // Get the main content
        let content = '';
        
        // Try to find structured data first (JSON-LD)
        const jsonLdScripts = document.querySelectorAll('script[type="application/ld+json"]');
        let structuredData = [];
        
        jsonLdScripts.forEach(script => {
            try {
                const data = JSON.parse(script.textContent);
                if (data['@type'] === 'Recipe' || (Array.isArray(data) && data.some(item => item['@type'] === 'Recipe'))) {
                    structuredData.push(data);
                }
            } catch (e) {
                // Ignore parsing errors
            }
        });
        
        // Extract meta tags
        const metaTags = {};
        document.querySelectorAll('meta').forEach(meta => {
            const property = meta.getAttribute('property') || meta.getAttribute('name');
            const content = meta.getAttribute('content');
            if (property && content) {
                metaTags[property] = content;
            }
        });
        
        // Get page title
        const title = document.title;
        
        // Get main content text
        const contentSelectors = [
            'article',
            'main',
            '[role="main"]',
            '.recipe',
            '.content',
            '.post-content',
            '.entry-content',
            'body'
        ];
        
        let mainElement = null;
        for (const selector of contentSelectors) {
            mainElement = document.querySelector(selector);
            if (mainElement) break;
        }
        
        if (mainElement) {
            // Clone to avoid modifying the actual page
            const clone = mainElement.cloneNode(true);
            
            // Remove unwanted elements
            const unwanted = clone.querySelectorAll('script, style, nav, header, footer, .ad, .advertisement, .social-share, .comments');
            unwanted.forEach(el => el.remove());
            
            content = clone.innerText || clone.textContent || '';
        } else {
            content = document.body.innerText || document.body.textContent || '';
        }
        
        // Clean up text
        content = content.replace(/\s+/g, ' ').trim();
        
        // Limit content length to avoid API limits
        const maxLength = 8000;
        if (content.length > maxLength) {
            content = content.substring(0, maxLength) + '\\n[Content truncated...]';
        }
        
        return {
            url: window.location.href,
            title: title,
            content: content,
            structuredData: structuredData,
            metaTags: metaTags,
            domain: window.location.hostname
        };
    }
    
    // Listen for messages from popup
    chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
        if (request.action === 'extractContent') {
            try {
                const extractedContent = extractPageContent();
                sendResponse({ success: true, data: extractedContent });
            } catch (error) {
                sendResponse({ success: false, error: error.message });
            }
        }
        return true; // Keep message channel open for async response
    });
    
    // Signal that content script is ready
    chrome.runtime.sendMessage({ action: 'contentScriptReady' });
    
})();