# Strava Poller

Standalone Strava API poller that sends webhooks to Home Assistant when data changes.

## Features

- Polls Strava API for activities outside of Home Assistant's async loop
- OAuth2 token refresh handled automatically
- Change detection via SHA256 hashing - only sends webhooks when data actually changes
- Rate limit awareness - respects Strava's API limits
- Token persistence across restarts
- Photo URL extraction for latest activities

## Setup

### 1. Create a Strava API Application

1. Go to https://www.strava.com/settings/api
2. Create an application
3. Note your Client ID and Client Secret

### 2. Get Initial Refresh Token

You need to authorize the application once to get a refresh token:

1. Visit: `https://www.strava.com/oauth/authorize?client_id=YOUR_CLIENT_ID&response_type=code&redirect_uri=http://localhost&scope=activity:read_all`
2. Authorize the app
3. You'll be redirected to `http://localhost?code=AUTHORIZATION_CODE`
4. Exchange the code for tokens:
   ```bash
   curl -X POST https://www.strava.com/oauth/token \
     -d client_id=YOUR_CLIENT_ID \
     -d client_secret=YOUR_CLIENT_SECRET \
     -d code=AUTHORIZATION_CODE \
     -d grant_type=authorization_code
   ```
5. Save the `refresh_token` from the response

### 3. Configure Environment Variables

```bash
# Required
STRAVA_CLIENT_ID=your-client-id
STRAVA_CLIENT_SECRET=your-client-secret
STRAVA_REFRESH_TOKEN=your-refresh-token
STRAVA_HA_WEBHOOK_ID=your-webhook-id

# Optional
STRAVA_HA_URL=http://homeassistant:8123
STRAVA_ACTIVITIES_INTERVAL=900  # 15 minutes
STRAVA_LOG_LEVEL=INFO
```

### 4. Configure Home Assistant

Copy `homeassistant/strava_webhook.yaml` to your Home Assistant packages directory and add to configuration.yaml:

```yaml
homeassistant:
  packages:
    strava_webhook: !include packages/strava_webhook.yaml
```

Generate a webhook ID and add to secrets.yaml:
```yaml
strava_webhook_id: "your-random-webhook-id-here"
```

### 5. Run with Docker

```bash
docker compose up -d
```

## Events Sent to Home Assistant

- `strava_activities_update` - List of recent activities (up to 50)
- `strava_latest_photos_update` - Photo URLs for the latest activity

## Rate Limits

Strava has a 100 requests per 15 minutes limit. The poller:
- Tracks rate limits from response headers
- Backs off when approaching limits
- Defaults to polling every 15 minutes to stay well under limits
