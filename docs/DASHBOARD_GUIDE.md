# SentinelCore Dashboard - User Guide

## 🎨 Overview

The SentinelCore Dashboard provides real-time visualization of your confidential AI system's operations, including data flow, policy decisions, PII redactions, and audit trails.

## 🚀 Accessing the Dashboard

**URL**: http://localhost:8000

The root URL automatically redirects to the dashboard.

**Alternative URLs**:
- Dashboard: http://localhost:8000/dashboard/index.html
- API Docs: http://localhost:8000/docs
- Health Check: http://localhost:8000/health

## 📊 Dashboard Features

### 1. Header Statistics

Real-time metrics displayed at the top:

- **Total Requests**: Number of chat requests processed
- **PII Redacted**: Count of PII items redacted in last 24 hours
- **Success Rate**: Percentage of successful requests

### 2. Request Pipeline Flow

Visual representation of the data processing pipeline:

```
User Request → Policy Check → Memory Load → LLM Generate → PII Filter → Response
```

Each step shows:
- Icon representation
- Step name
- Brief description

**Hover effects**: Steps highlight on hover to show active processing stages

### 3. Recent Requests Table

Displays the 20 most recent requests with:

- **Timestamp**: When the request was made
- **User ID**: Identifier of the user
- **Type**: Request type (chat, forget, etc.)
- **Policy**: Policy applied to the request
- **Redactions**: Number of PII items redacted
- **Status**: Success/Failed badge
- **Actions**: "View" button for detailed inspection

**Features**:
- Auto-refreshes every 10 seconds
- Click "Refresh" button for manual update
- Click "View" to see full request details

### 4. PII Redaction Statistics

Four stat cards showing redaction counts by type:

- 📧 **Emails Redacted**: Email addresses
- 🔢 **SSNs Redacted**: Social Security Numbers
- 📱 **Phones Redacted**: Phone numbers
- 👤 **Names Redacted**: Person names

**Visual Design**:
- Color-coded icons
- Animated hover effects
- Real-time updates

### 5. Request Detail Modal

Click "View" on any request to see:

**Basic Information**:
- Timestamp
- User ID
- Request type
- Policy applied

**Content**:
- Original prompt (what user sent)
- Filtered response (after PII redaction)

**PII Redactions**:
- Type of PII detected
- Original value → Redacted placeholder
- Example: `john@example.com → [EMAIL]`

**Policy Violations** (if any):
- Blocked keywords detected
- Policy rules violated

**Status**:
- Success/Failed indicator

## 🎨 Design Features

### Modern Dark Theme
- Deep blue/purple gradient background
- Card-based layout with glassmorphism effects
- Smooth animations and transitions

### Interactive Elements
- Hover effects on all cards
- Animated data flow arrows
- Pulsing logo icon
- Smooth modal animations

### Responsive Design
- Works on desktop, tablet, and mobile
- Adaptive grid layouts
- Touch-friendly buttons

## 🔄 Auto-Refresh

The dashboard automatically refreshes data every **10 seconds**.

**Manual Refresh**:
- Click the "🔄 Refresh" button in the Recent Requests section

## 🎯 Use Cases

### 1. Monitoring PII Redaction
Watch real-time as sensitive information is detected and redacted:
1. Send a chat request with PII
2. View the request in the table
3. Click "View" to see what was redacted
4. Check PII statistics for trends

### 2. Auditing Policy Decisions
Track which policies are being applied:
1. Review Recent Requests table
2. Check "Policy" column
3. Click "View" for policy violation details

### 3. Debugging Failed Requests
Investigate why requests failed:
1. Look for red "Failed" badges
2. Click "View" on failed request
3. Check policy violations
4. Review error details

### 4. Compliance Reporting
Generate compliance evidence:
1. Review audit logs
2. Export redaction statistics
3. Document policy enforcement
4. Show transparent data processing

## 🛠️ Technical Details

### Technology Stack
- **HTML5**: Semantic markup
- **CSS3**: Modern styling with gradients, animations
- **Vanilla JavaScript**: No framework dependencies
- **Google Fonts**: Inter font family

### API Endpoints Used
- `GET /audit/logs?limit=20` - Fetch recent requests
- `GET /audit/stats` - Fetch statistics

### Browser Compatibility
- Chrome/Edge: ✅ Full support
- Firefox: ✅ Full support
- Safari: ✅ Full support
- Mobile browsers: ✅ Responsive design

## 📝 Tips & Best Practices

### Performance
- Dashboard is lightweight (~100KB total)
- Auto-refresh can be disabled by modifying `app.js`
- Limit displayed logs to 20 for optimal performance

### Security
- Dashboard shows filtered data only
- Original PII is never displayed
- All data fetched via secure API

### Customization
- Colors: Edit CSS variables in `styles.css`
- Refresh interval: Change `setInterval` in `app.js`
- Table columns: Modify HTML in `index.html`

## 🐛 Troubleshooting

### Dashboard shows "Loading data..."
**Cause**: Backend server not running or API unreachable

**Solution**:
```bash
# Check if server is running
curl http://localhost:8000/health

# Restart server if needed
python -m uvicorn backend.main:app --reload
```

### No requests showing
**Cause**: No chat requests have been made yet

**Solution**:
```bash
# Send a test request
python test_sentinelcore.py
```

### Modal won't close
**Cause**: JavaScript error

**Solution**:
- Click outside the modal
- Press ESC key
- Refresh the page

### Statistics not updating
**Cause**: Auto-refresh disabled or API error

**Solution**:
- Click "Refresh" button manually
- Check browser console for errors (F12)
- Verify API endpoints are accessible

## 🎓 Advanced Usage

### Embedding in iframe
```html
<iframe src="http://localhost:8000/dashboard/index.html" 
        width="100%" height="800px"></iframe>
```

### Custom Styling
Edit `dashboard/styles.css` to match your brand:
```css
:root {
    --accent-primary: #your-color;
    --bg-primary: #your-bg-color;
}
```

### Adding New Metrics
1. Add HTML element in `index.html`
2. Fetch data in `app.js`
3. Update UI in `updateUI()` function

## 📚 Related Documentation

- [README.md](../README.md) - Project overview
- [QUICKSTART.md](../QUICKSTART.md) - Getting started guide
- [API Documentation](http://localhost:8000/docs) - Interactive API docs

## 🎉 Summary

The SentinelCore Dashboard provides:
- ✅ Real-time monitoring of confidential AI operations
- ✅ Transparent visualization of data processing
- ✅ Detailed audit trail for compliance
- ✅ Beautiful, modern interface
- ✅ Zero-configuration setup

**Access it now**: http://localhost:8000
