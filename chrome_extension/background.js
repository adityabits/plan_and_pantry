// Background service worker
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (request.action === 'contentScriptReady') {
        // Content script is ready, no action needed
        return;
    }
    
    // Handle other background tasks if needed
    return true;
});

// Set up extension icon and context
chrome.runtime.onInstalled.addListener(() => {
    console.log('Plan And Pantry Recipe Saver extension installed');
});