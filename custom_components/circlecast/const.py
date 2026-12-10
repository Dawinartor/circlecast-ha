"""Constants of the CircleCast integration."""

from datetime import timedelta

DOMAIN = "circlecast"

# Address of the CircleCast backend (Azure Function App). Can be changed later with
# "Reconfigure", e.g. when CircleCast moves to its own domain.
DEFAULT_SERVER = "https://func-pager-dev-gwc-001-dahsgebwc7fsahfn.germanywestcentral-01.azurewebsites.net"

CONF_SERVER = "server"
CONF_PIN = "pin"
CONF_DEVICE_ID = "device_id"
CONF_TOKEN = "token"
CONF_CIRCLE_NAME = "circle_name"
# Options form (server from Patch 78): the channels this device subscribes to, and the important ones
CONF_SUBSCRIBED = "subscribed"
CONF_IMPORTANT = "important"

# GET /api/device/latest every minute; while nothing changed the server answers 304 without a body
UPDATE_INTERVAL = timedelta(seconds=60)
# "Sent today" and the quiet hours (POST /api/status) change rarely: every 10 minutes and after sending
STATUS_INTERVAL = timedelta(minutes=10)

EVENT_MESSAGE = "message"
EVENT_ANNOUNCEMENT = "announcement"

# The dashboard card is served by the integration itself
STATIC_URL = "/circlecast_static"
CARD_FILE = "circlecast-card.js"
