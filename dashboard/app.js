// SentinelCore Dashboard JavaScript

const API_BASE_URL = 'http://localhost:8000';

// State
let currentData = {
    logs: [],
    stats: {},
    redactionCounts: {
        email: 0,
        ssn: 0,
        phone: 0,
        name: 0
    }
};

// Initialize dashboard
document.addEventListener('DOMContentLoaded', () => {
    console.log('🛡️ SentinelCore Dashboard Initialized');
    refreshData();
    
    // Auto-refresh every 10 seconds
    setInterval(refreshData, 10000);
});

// Fetch all data
async function refreshData() {
    try {
        await Promise.all([
            fetchAuditLogs(),
            fetchAuditStats()
        ]);
        
        updateUI();
    } catch (error) {
        console.error('Error refreshing data:', error);
        showError('Failed to fetch data from server');
    }
}

// Fetch audit logs
async function fetchAuditLogs() {
    try {
        const response = await fetch(`${API_BASE_URL}/audit/logs?limit=20`);
        if (!response.ok) throw new Error('Failed to fetch logs');
        
        const data = await response.json();
        currentData.logs = data.logs || [];
        
        // Calculate redaction counts
        calculateRedactionCounts();
    } catch (error) {
        console.error('Error fetching audit logs:', error);
        throw error;
    }
}

// Fetch audit statistics
async function fetchAuditStats() {
    try {
        const response = await fetch(`${API_BASE_URL}/audit/stats`);
        if (!response.ok) throw new Error('Failed to fetch stats');
        
        const data = await response.json();
        currentData.stats = data;
    } catch (error) {
        console.error('Error fetching audit stats:', error);
        throw error;
    }
}

// Calculate redaction counts from logs
function calculateRedactionCounts() {
    const counts = {
        email: 0,
        ssn: 0,
        phone: 0,
        name: 0
    };
    
    currentData.logs.forEach(log => {
        if (log.redactions_made) {
            try {
                const redactions = JSON.parse(log.redactions_made);
                redactions.forEach(r => {
                    const type = r.type.toLowerCase();
                    if (counts.hasOwnProperty(type)) {
                        counts[type]++;
                    }
                });
            } catch (e) {
                // Ignore parsing errors
            }
        }
    });
    
    currentData.redactionCounts = counts;
}

// Update UI with current data
function updateUI() {
    updateHeaderStats();
    updateRequestsTable();
    updateRedactionStats();
}

// Update header statistics
function updateHeaderStats() {
    const stats = currentData.stats;
    
    document.getElementById('totalRequests').textContent = stats.total_requests || 0;
    document.getElementById('totalRedactions').textContent = stats.total_redactions_24h || 0;
    
    // Calculate success rate
    const total = stats.total_requests || 0;
    const successful = stats.successful_requests || 0;
    const rate = total > 0 ? Math.round((successful / total) * 100) : 100;
    document.getElementById('successRate').textContent = `${rate}%`;
}

// Update requests table
function updateRequestsTable() {
    const tbody = document.getElementById('requestsTableBody');
    
    if (currentData.logs.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7" class="loading">No requests found</td></tr>';
        return;
    }
    
    tbody.innerHTML = currentData.logs.map(log => {
        const timestamp = new Date(log.timestamp).toLocaleString();
        const redactionCount = getRedactionCount(log);
        const statusBadge = log.success 
            ? '<span class="badge badge-success">Success</span>'
            : '<span class="badge badge-danger">Failed</span>';
        
        return `
            <tr>
                <td>${timestamp}</td>
                <td>${truncate(log.user_id, 20)}</td>
                <td>${log.request_type}</td>
                <td>${log.policy_applied || 'default'}</td>
                <td>${redactionCount}</td>
                <td>${statusBadge}</td>
                <td>
                    <button class="btn btn-secondary" onclick="showRequestDetail(${log.id})">
                        <span class="btn-icon">👁️</span>
                        View
                    </button>
                </td>
            </tr>
        `;
    }).join('');
}

// Update redaction statistics
function updateRedactionStats() {
    const counts = currentData.redactionCounts;
    
    document.getElementById('emailCount').textContent = counts.email;
    document.getElementById('ssnCount').textContent = counts.ssn;
    document.getElementById('phoneCount').textContent = counts.phone;
    document.getElementById('nameCount').textContent = counts.name;
}

// Show request detail modal
async function showRequestDetail(logId) {
    const log = currentData.logs.find(l => l.id === logId);
    if (!log) return;
    
    const modal = document.getElementById('requestModal');
    const modalBody = document.getElementById('modalBody');
    
    // Parse redactions
    let redactions = [];
    try {
        redactions = log.redactions_made ? JSON.parse(log.redactions_made) : [];
    } catch (e) {
        redactions = [];
    }
    
    // Parse policy violations
    let violations = [];
    try {
        violations = log.policy_violations ? JSON.parse(log.policy_violations) : [];
    } catch (e) {
        violations = [];
    }
    
    modalBody.innerHTML = `
        <div class="detail-card">
            <div class="detail-label">Timestamp</div>
            <div class="detail-value">${new Date(log.timestamp).toLocaleString()}</div>
        </div>
        
        <div class="detail-card">
            <div class="detail-label">User ID</div>
            <div class="detail-value">${log.user_id}</div>
        </div>
        
        <div class="detail-card">
            <div class="detail-label">Request Type</div>
            <div class="detail-value">${log.request_type}</div>
        </div>
        
        <div class="detail-card">
            <div class="detail-label">Policy Applied</div>
            <div class="detail-value">${log.policy_applied || 'default'}</div>
        </div>
        
        <div class="detail-card">
            <div class="detail-label">Original Prompt</div>
            <div class="detail-value">${escapeHtml(log.prompt || 'N/A')}</div>
        </div>
        
        <div class="detail-card">
            <div class="detail-label">Filtered Response</div>
            <div class="detail-value">${escapeHtml(log.response || 'N/A')}</div>
        </div>
        
        ${redactions.length > 0 ? `
            <div class="detail-card">
                <div class="detail-label">PII Redactions (${redactions.length})</div>
                ${redactions.map(r => `
                    <div class="redaction-item">
                        <span class="redaction-type">${r.type}</span>
                        <span class="redaction-arrow">→</span>
                        <span>${escapeHtml(r.type)} → ${escapeHtml(r.redacted)}</span>
                    </div>
                `).join('')}
            </div>
        ` : ''}
        
        ${violations.length > 0 ? `
            <div class="detail-card" style="border-left-color: var(--accent-danger);">
                <div class="detail-label">Policy Violations</div>
                ${violations.map(v => `
                    <div class="redaction-item">
                        <span class="redaction-type" style="color: var(--accent-danger);">⚠️ ${v}</span>
                    </div>
                `).join('')}
            </div>
        ` : ''}
        
        <div class="detail-card">
            <div class="detail-label">Status</div>
            <div class="detail-value">
                ${log.success 
                    ? '<span class="badge badge-success">Success</span>'
                    : '<span class="badge badge-danger">Failed</span>'}
            </div>
        </div>
    `;
    
    modal.classList.add('active');
}

// Close modal
function closeModal() {
    const modal = document.getElementById('requestModal');
    modal.classList.remove('active');
}

// Close modal on background click
document.getElementById('requestModal')?.addEventListener('click', (e) => {
    if (e.target.id === 'requestModal') {
        closeModal();
    }
});

// Utility functions
function getRedactionCount(log) {
    try {
        const redactions = log.redactions_made ? JSON.parse(log.redactions_made) : [];
        return redactions.length;
    } catch (e) {
        return 0;
    }
}

function truncate(str, maxLength) {
    if (!str) return 'N/A';
    return str.length > maxLength ? str.substring(0, maxLength) + '...' : str;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function showError(message) {
    console.error(message);
    // Could add a toast notification here
}

// Export for testing
if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
        refreshData,
        showRequestDetail,
        closeModal
    };
}
