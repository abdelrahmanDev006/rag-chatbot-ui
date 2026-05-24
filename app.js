document.addEventListener('DOMContentLoaded', () => {
    const chatMessages = document.getElementById('chat-messages');
    const chatForm = document.getElementById('chat-form');
    const userInput = document.getElementById('user-input');
    const submitBtn = document.getElementById('submit-btn');
    
    // Modal Elements
    const settingsBtn = document.getElementById('settings-btn');
    const settingsModal = document.getElementById('settings-modal');
    const closeModalBtn = document.getElementById('close-modal');
    const saveSettingsBtn = document.getElementById('save-settings');
    const webhookUrlInput = document.getElementById('webhook-url');
    
    // File Upload Elements
    const fileUpload = document.getElementById('file-upload');
    const fileStatusContainer = document.getElementById('file-status-container');
    const fileName = document.getElementById('file-name');
    const removeFileBtn = document.getElementById('remove-file-btn');

    // Default Webhook URL (from localStorage if exists)
    let n8nWebhookUrl = localStorage.getItem('n8n_webhook_url') || webhookUrlInput.value;
    webhookUrlInput.value = n8nWebhookUrl;

    // Scroll to bottom of chat
    const scrollToBottom = () => {
        chatMessages.scrollTop = chatMessages.scrollHeight;
    };

    // Add message to chat
    const addMessage = (content, isBot = false) => {
        const messageDiv = document.createElement('div');
        messageDiv.className = `message ${isBot ? 'bot-message' : 'user-message'}`;
        
        const time = new Date().toLocaleTimeString('ar-EG', { hour: '2-digit', minute: '2-digit' });
        
        messageDiv.innerHTML = `
            <div class="message-content">${content}</div>
            <div class="message-time">${time}</div>
        `;
        
        chatMessages.appendChild(messageDiv);
        scrollToBottom();
    };

    // Show typing indicator
    const showTypingIndicator = () => {
        const typingDiv = document.createElement('div');
        typingDiv.className = 'message bot-message';
        typingDiv.id = 'typing-indicator';
        
        typingDiv.innerHTML = `
            <div class="message-content">
                <div class="typing-indicator">
                    <div class="typing-dot"></div>
                    <div class="typing-dot"></div>
                    <div class="typing-dot"></div>
                </div>
            </div>
        `;
        
        chatMessages.appendChild(typingDiv);
        scrollToBottom();
        return typingDiv;
    };

    // Remove typing indicator
    const removeTypingIndicator = () => {
        const indicator = document.getElementById('typing-indicator');
        if (indicator) {
            indicator.remove();
        }
    };

    // Handle File Selection
    fileUpload.addEventListener('change', () => {
        if (fileUpload.files && fileUpload.files.length > 0) {
            fileName.textContent = fileUpload.files[0].name;
            fileStatusContainer.classList.remove('hidden');
        } else {
            fileStatusContainer.classList.add('hidden');
        }
    });

    removeFileBtn.addEventListener('click', () => {
        fileUpload.value = '';
        fileStatusContainer.classList.add('hidden');
    });

    // Handle Form Submit
    chatForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const message = userInput.value.trim();
        const file = fileUpload.files ? fileUpload.files[0] : null;
        
        if (!message && !file) return;

        // Disable input while processing
        userInput.value = '';
        userInput.disabled = true;
        submitBtn.disabled = true;

        // Show typing indicator
        showTypingIndicator();

        try {
            if (file) {
                // Upload File Flow
                addMessage(`جاري رفع وتخزين المستند: ${file.name}...`, false);
                
                const uploadUrl = n8nWebhookUrl.replace('/chat', '/upload');
                
                const formData = new FormData();
                formData.append('file', file);
                
                const uploadResponse = await fetch(uploadUrl, {
                    method: 'POST',
                    body: formData,
                    headers: { 
                        'ngrok-skip-browser-warning': 'true' 
                    }
                });

                if (!uploadResponse.ok) {
                    throw new Error('فشل رفع الملف إلى قاعدة البيانات');
                }
                
                // Clear file selection after upload
                fileUpload.value = '';
                fileStatusContainer.classList.add('hidden');
                
                if (!message) {
                    removeTypingIndicator();
                    addMessage("تم استيعاب الملف بنجاح وحفظه في الذاكرة! يمكنك الآن سؤالي عن محتواه.", true);
                    userInput.disabled = false;
                    submitBtn.disabled = false;
                    userInput.focus();
                    return;
                }
            }

            if (message) {
                // Add user message if there's text
                if (!file) addMessage(message, false);

                // Send request to n8n Webhook
                const response = await fetch(n8nWebhookUrl, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'ngrok-skip-browser-warning': 'true',
                    },
                    body: JSON.stringify({
                        sessionId: 'user-123',
                        action: 'sendMessage',
                        chatInput: message
                    })
                });

                if (!response.ok) {
                    throw new Error('فشل الاتصال بالخادم');
                }

                const data = await response.json();
                removeTypingIndicator();
                
                const botResponse = data.output || "لم يتم تلقي رد مفهوم من الخادم.";
                addMessage(botResponse, true);
            }

        } catch (error) {
            console.error('Error:', error);
            removeTypingIndicator();
            addMessage('عذراً، حدث خطأ. يرجى التأكد من تشغيل السيرفر وأن رابط Webhook صحيح.', true);
        } finally {
            // Re-enable input
            userInput.disabled = false;
            submitBtn.disabled = false;
            userInput.focus();
        }
    });

    // Settings Modal Logic
    settingsBtn.addEventListener('click', () => {
        settingsModal.classList.add('active');
    });

    closeModalBtn.addEventListener('click', () => {
        settingsModal.classList.remove('active');
    });

    saveSettingsBtn.addEventListener('click', () => {
        const newUrl = webhookUrlInput.value.trim();
        if (newUrl) {
            n8nWebhookUrl = newUrl;
            localStorage.setItem('n8n_webhook_url', newUrl);
            settingsModal.classList.remove('active');
            
            // Optional: notify user
            addMessage('تم تحديث رابط n8n بنجاح. أنا جاهز للعمل!', true);
        }
    });

    // Close modal when clicking outside
    settingsModal.addEventListener('click', (e) => {
        if (e.target === settingsModal) {
            settingsModal.classList.remove('active');
        }
    });
});
