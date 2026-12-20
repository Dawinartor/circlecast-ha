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
# Own IoT Hub identity (server from Patch 80): the device ID tells whether they still belong to it
CONF_IOT_HOST = "iot_host"
CONF_IOT_DEVICE = "iot_device_id"
CONF_IOT_KEY = "iot_key"
# Options form (server from Patch 78): the channels this device subscribes to, and the important ones
CONF_SUBSCRIBED = "subscribed"
CONF_IMPORTANT = "important"

# Without the IoT Hub connection (older server, or while it is down): GET /api/device/latest every
# minute; while nothing changed the server answers 304 without a body
UPDATE_INTERVAL = timedelta(seconds=60)
# Connected to IoT Hub: new messages come as a nudge, asking only now and then to be sure
LINKED_INTERVAL = timedelta(minutes=30)
# "Sent today" and the quiet hours (POST /api/status) change rarely: every 10 minutes and after sending
STATUS_INTERVAL = timedelta(minutes=10)

EVENT_MESSAGE = "message"
EVENT_ANNOUNCEMENT = "announcement"

# The dashboard card is served by the integration itself
STATIC_URL = "/circlecast_static"
CARD_FILE = "circlecast-card.js"
