# -*- coding: utf-8 -*-
import terrariumLogging

logger = terrariumLogging.logging.getLogger(__name__)

import gettext
import threading
import json
import datetime
import functools
import re
import base64
import requests

from PIL import Image
from uuid import uuid4
from pathlib import Path
from hashlib import md5

from bottle import (
    BaseRequest,
    default_app,
    request,
    redirect,
    static_file,
    jinja2_template,
    response,
    auth_basic,
    HTTPError,
    RouteBuildError,
)

# Increase bottle memory to max 5MB to process images in WYSIWYG editor
BaseRequest.MEMFILE_MAX = 5 * 1024 * 1024

from bottle.ext.websocket import GeventWebSocketServer, websocket
from queue import Queue, Empty

from terrariumUtils import terrariumUtils
from terrariumAPI import terrariumAPI
from terrariumAuthAPI import terrariumAuthAPI


class terrariumWebserver(object):
    def __init__(self, terrariumEngine) -> None:
        # Define caching timeouts per url/path
        self.__caching_timeouts = [
            {"path": re.compile(r"^/webcam/.*\.m3u8$", re.I), "timeout": 2},  #  2 Seconds
            {"path": re.compile(r"^/webcam/.*\.ts$", re.I), "timeout": 10},  # 10 Seconds
            {"path": re.compile(r"^/webcam/.*\.jpg(\?.*)?$", re.I), "timeout": 30},  # 30 Seconds
            {"path": re.compile(r"^/api/", re.I), "timeout": 60},  #  1 Minute
            {"path": re.compile(r"^/background", re.I), "timeout": 60 * 60},  #  1 Hour
            {"path": re.compile(r"^/(media|css|img|js|webfonts)/", re.I), "timeout": 1 * 24 * 60 * 60},  # 1 Day
            {"path": re.compile(r"^/(main\..*)", re.I), "timeout": 1 * 24 * 60 * 60},  # 1 Day
            {"path": re.compile(r"^/favicon\.ico", re.I), "timeout": 1 * 24 * 60 * 60},  # 1 Day
        ]

        # This secret will change every reboot. So cookies will not work anymore after a reboot.
        self.cookie_secret = uuid4().bytes
        self.bottle = default_app()  # This is needed to get the APISpec BottlePlugin to work
        self.engine = terrariumEngine
        self.websocket = terrariumWebsocket(self)
        self.api = terrariumAPI(self)
        self.auth_api = terrariumAuthAPI(self)

        # Load language
        try:
            gettext.translation("terrariumpi", "locales/", languages=[self.active_language]).install()
        except:
            gettext.translation("terrariumpi", "locales/", languages=["en_US"]).install()

        # Load the routes
        self.__routes()

    # Custom HTTP authentication routine. This way there is an option to optional secure the hole web interface
    def _get_client_ip(self):
        return self.auth_api.get_client_ip()

    def __auth_basic(self, check, required: bool, realm: str = "private", text: str = "Access denied"):
        """Callback decorator to require HTTP auth (basic).
        TODO: Add route(check_auth=...) parameter."""

        def decorator(func):
            @functools.wraps(func)
            def wrapper(*a, **ka):
                # Get user info from auth request, then from cookie or else nothing
                user, password = request.auth or json.loads(
                    request.get_cookie("auth", secret=self.cookie_secret) or "[null, null]"
                )

                client_ip = self._get_client_ip()
                two_fa_enabled = terrariumUtils.is_true(self.engine.settings.get("two_fa_enabled", False))
                session = None
                session_token = request.get_cookie("session_token")
                if session_token:
                    try:
                        session = self.engine.auth.verify_session(session_token, client_ip)
                    except Exception as ex:
                        logger.debug(f"Failed to verify session token: {ex}")

                session_authenticated = session is not None
                if session_authenticated:
                    user = session.get("username")
                    password = None

                if int(self.engine.settings["always_authenticate"]) != -1 and (
                    required or terrariumUtils.is_true(self.engine.settings["always_authenticate"])
                ):
                    if two_fa_enabled:
                        if not session_authenticated:
                            err = HTTPError(401, text)
                            err.add_header("WWW-Authenticate", f'Basic realm="{realm}"')
                            return err
                    else:
                        # If user has a valid session, they're authenticated via session token
                        if not session_authenticated and (user is None or not check(user, password)):
                            err = HTTPError(401, text)
                            err.add_header("WWW-Authenticate", f'Basic realm="{realm}"')
                            if user is not None or password is not None:
                                self.engine.notification.message(
                                    "authentication_error", {"ip": client_ip, "username": user}, []
                                )
                                logger.warning(f"Incorrect login detected using username '{user}' from ip {client_ip}")
                                password = None
                            return err

                if request.method.lower() in ["get", "head", "options"]:
                    self.__add_caching_headers(response, request.fullpath)
                    if not two_fa_enabled and check(user, password):
                        # Update the cookie timeout so that we are staying logged in as long as we are working on the interface
                        response.set_cookie(
                            "auth",
                            request.get_cookie("auth", secret=self.cookie_secret) or "[null,null]",
                            secret=self.cookie_secret,
                            **{"max_age": 3600, "path": "/"},
                        )

                elif request.method.lower() in ["post", "put", "delete"]:
                    response.set_cookie("no-cache", "1", secret=None, **{"max_age": 90, "path": "/"})
                    response.set_header("Cache-Control", "no-cache")

                return func(*a, **ka)

            return wrapper

        return decorator

    def __clear_authentication(self, user, password: str) -> bool:
        return True

    def __add_caching_headers(self, response, fullpath) -> None:
        if 200 == response.status_code:
            # Add the caching headers
            for caching in self.__caching_timeouts:
                if caching["path"].search(request.fullpath):
                    response.expires = datetime.datetime.now().timestamp() + caching["timeout"]
                    response.set_header("Cache-Control", f'public, max-age={caching["timeout"]}')

                elif "/" == request.fullpath or re.search(r"\.html$", request.fullpath, re.IGNORECASE):
                    response.set_header("Cache-Control", "no-cache")
                    if isinstance(response.body, str):
                        response.set_header("Etag", md5(response.body.encode()).hexdigest())

    def __template_variables(self, template):
        _ = terrariumUtils.get_translator(self.engine.active_language)

        def unit_variables():
            units = {}
            for unit in self.engine.units:
                units[unit] = {"name": _(unit), "value": self.engine.units[unit]}

            return units

        token = request.get_cookie("session_token")
        session = self.engine.auth.verify_session(token, self._get_client_ip()) if token else None
        authenticated = session is not None
        try:
            if not authenticated and not terrariumUtils.is_true(self.engine.settings.get("two_fa_enabled", False)):
                user, password = json.loads(request.get_cookie("auth", secret=self.cookie_secret) or "[null, null]")
                authenticated = self.engine.authenticate(user, password)
        except Exception as ex:
            # Some strange cookie error when cleared... we can ignore that
            logger.debug(f"Clear cookie issue: {ex}")

        # Variables
        variables = {
            "session_login": session is not None,
            "authenticated": int(self.engine.settings["always_authenticate"]) == -1 or authenticated,
            "username": self.engine.settings["username"],
            "lang": self.engine.active_language.replace("_", "-"),
            "currency": self.engine.settings["currency"],
            "title": self.engine.settings["title"],
            "version": self.engine.settings["version"],
            "template": template,
            "device": self.engine.settings["device"],
            "profile_image": self.engine.settings["profile_image"].lstrip("/"),
            "favicon": self.engine.settings["favicon"].lstrip("/"),
            "gitversion": self.engine.settings["gitversion"],
            "docker": str(terrariumUtils.is_docker()).lower(),
            "units": unit_variables(),
            "available_sensor_types": list(map(lambda sensor: sensor["id"], self.engine.sensor_types_loaded)),
            "show_gauge_overview": str(self.engine.settings["all_gauges_on_single_page"]).lower(),
            "dashboard_mode": self.engine.settings["dashboard_mode"],
            "graph_smooth_value": self.engine.settings["graph_smooth_value"],
            "gauge_values_alarm": str(self.engine.settings["gauge_values_alarm"]).lower(),
            "gauge_values_limit": str(self.engine.settings["gauge_values_limit"]).lower(),
            "gauge_values_measurements": str(self.engine.settings["gauge_values_measurements"]).lower(),
            "auto_dark_mode": str(self.engine.settings["auto_dark_mode"]).lower(),
            "is_night": str(not (self.engine.weather is None or self.engine.weather.is_day)).lower(),
            "graph_limit_min_max": str(self.engine.settings["graph_limit_min_max"]).lower(),
            "graph_period": self.engine.settings["graph_period"],
        }

        # Template functions
        # variables['url_for'] = self.url_for
        # variables['_']  = _

        return variables

    def authenticate(self, required: bool = False):
        _ = terrariumUtils.get_translator(self.engine.active_language)

        return self.__auth_basic(
            self.engine.authenticate,
            required,
            _("TerrariumPI") + " " + _("Authentication"),
            _("Authenticate to make any changes"),
        )

    def render_page(self, page: str = "index"):
        page_name = None
        if page.endswith("_sensors"):
            page_name = page
            page = "sensors"

        page = Path(f"public/{page}.html")
        if not page.is_file():
            return HTTPError(404, "Page does not exist.")

        if page_name is None:
            page_name = page.name

        variables = self.__template_variables(page_name)
        response.set_header("Cache-Control", "private, no-store")
        variables["ajax"] = request.is_ajax

        response.content_type = "text/html; charset=UTF-8"
        return jinja2_template(f"{page}", **variables)

    def unsplash_background(self):
        access_key = self.engine.settings.get("unsplash_access_key")
        if access_key is None or "" == access_key:
            return {}

        query_string = self.engine.settings.get("unsplash_query", "green forest")
        if "" == query_string:
            query_string = "green forrest"

        headers = {"Authorization": f"Client-ID {access_key}"}
        query_params = {"query": query_string, "orientation": "landscape"}
        background_image = requests.get("https://api.unsplash.com/photos/random/", params=query_params, headers=headers)

        if background_image.ok:
            background_image = background_image.json()
            data = {
                "description": background_image["description"] or background_image["alt_description"],
                "links": {"html": background_image["links"]["html"]},
                "urls": {"full": background_image["urls"]["full"] + "&w=1920"},
                "user": {"name": background_image["user"]["name"]},
            }

            return data

        return {}

    def _static_file_gui(self, filename, root: str = ""):
        return self._static_file(filename, f"public/{root}")

    def _static_file(self, filename, root: str = ""):
        # Backwards compatibility for '/static/' folder
        if root == "static":
            filename = filename.split("/")
            root = f"public/{filename[0]}"
            filename = "/".join(filename[1:])

        staticfile = static_file(filename, root=root)
        if isinstance(staticfile, HTTPError):
            # File does not exists, so just return the error
            return staticfile

        self.__add_caching_headers(staticfile, f"{root}/{filename}")

        encoding = None
        encoding_extension = ""
        if "br" in request.headers.get("Accept-Encoding", ""):
            encoding = encoding_extension = "br"
        elif "gzip" in request.headers.get("Accept-Encoding", ""):
            encoding = "gzip"
            encoding_extension = "gz"

        if encoding is not None:
            encoded_staticfile = static_file(
                filename + "." + encoding_extension,
                root=root,
                mimetype=staticfile.get_header("Content-Type"),
            )
            if not isinstance(encoded_staticfile, HTTPError):
                encoded_staticfile.set_header("content-encoding", encoding)
                self.__add_caching_headers(encoded_staticfile, f"{root}/{filename}")
                staticfile = encoded_staticfile

        staticfile.add_header("Vary", "Accept-Encoding")
        return staticfile

    def _get_nocturnal_eye_stream(self):
        """Return the HLS stream manifest for nocturnal-eye gecko monitoring without authentication"""
        import glob

        # Determine allowed CORS origin based on configuration and request
        request_origin = request.headers.get("Origin")
        allowed_origins = self.engine.settings.get("nocturnal_eye_allowed_origins", [])
        cors_origin = None
        if request_origin and isinstance(allowed_origins, (list, tuple, set)):
            if request_origin in allowed_origins:
                cors_origin = request_origin
        elif request_origin and allowed_origins == "*":
            # If explicitly configured as "*", allow any origin (opt-in)
            cors_origin = request_origin

        # CORS headers for cross-origin access (only if origin is allowed)
        cors_headers = {
            "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
            "Access-Control-Allow-Headers": "Origin, Accept, Content-Type, X-Requested-With",
        }
        if cors_origin:
            cors_headers["Access-Control-Allow-Origin"] = cors_origin

        # Handle OPTIONS preflight request for CORS
        if request.method == "OPTIONS":
            if not cors_origin:
                # Origin not allowed or not configured for CORS access
                return HTTPError(403, "CORS origin not allowed")
            for header, value in cors_headers.items():
                response.set_header(header, value)
            return ""
        # Find the latest webcam stream directory
        webcam_dir = Path("/dev/shm/webcam")
        if not webcam_dir.exists():
            for header, value in cors_headers.items():
                response.set_header(header, value)
            return HTTPError(404, "Webcam stream not available")

        # Get the first (usually only) subdirectory
        stream_dirs = list(webcam_dir.glob("*/stream.m3u8"))
        if not stream_dirs:
            for header, value in cors_headers.items():
                response.set_header(header, value)
            return HTTPError(404, "No active stream found")

        stream_file = stream_dirs[0]

        # Read and return the m3u8 file
        try:
            response.content_type = "application/vnd.apple.mpegurl"
            response.set_header("Cache-Control", "no-cache, no-store, must-revalidate")
            response.set_header("Pragma", "no-cache")
            response.set_header("Expires", "0")
            # Set CORS headers on response object for successful response
            for header, value in cors_headers.items():
                response.set_header(header, value)

            with open(stream_file, "r") as f:
                content = f.read()

            # Convert relative paths to host-relative URLs so clients use the same origin as the manifest
            # This avoids breaking playback when the configured host is not reachable by the client.
            content = re.sub(r"^(chunk_\d+\.ts)$", "/nocturnal-eye/chunks/\\1", content, flags=re.MULTILINE)

            return content
        except Exception as e:
            logger.error(f"Error reading stream: {e}")
            for header, value in cors_headers.items():
                response.set_header(header, value)
            return HTTPError(500, "Error reading stream")

    def _get_nocturnal_eye_chunk(self, filename):
        """Serve HLS stream chunks for nocturnal-eye"""
        from pathlib import Path
        import re

        # Handle CORS preflight requests
        if request.method == "OPTIONS":
            response.set_header("Access-Control-Allow-Origin", "*")
            response.set_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
            response.set_header("Access-Control-Allow-Headers", "Origin, Accept, Content-Type, X-Requested-With")
            response.status = 204
            return ""
        # Validate filename to prevent path traversal attacks
        # Only allow alphanumeric characters, dots, underscores, and hyphens
        # This prevents path separators (/, \) and traversal sequences (..)
        if not re.match(r"^[a-zA-Z0-9._-]+$", filename):
            return HTTPError(400, "Invalid filename")

        # Find the webcam stream directory
        webcam_dir = Path("/dev/shm/webcam")
        if not webcam_dir.exists():
            return HTTPError(404, "Webcam stream not available")

        # Get the first subdirectory
        stream_dirs = list(webcam_dir.glob("*/"))
        if not stream_dirs:
            return HTTPError(404, "No active stream found")

        chunk_file = stream_dirs[0] / filename

        # Resolve the path and verify it's still within the stream directory
        try:
            resolved_chunk = chunk_file.resolve()
            resolved_stream_dir = stream_dirs[0].resolve()
            if not str(resolved_chunk).startswith(str(resolved_stream_dir)):
                return HTTPError(403, "Access denied")
        except Exception:
            return HTTPError(400, "Invalid file path")

        # Verify the file exists and is a valid chunk
        if not resolved_chunk.exists() or not (filename.endswith(".ts") or filename.endswith(".jpg")):
            return HTTPError(404, "Chunk not found")

        try:
            response.set_header("Cache-Control", "public, max-age=10")
            response.set_header("Access-Control-Allow-Origin", "*")
            response.set_header("Access-Control-Allow-Methods", "GET, HEAD")
            response.set_header("Access-Control-Allow-Headers", "Origin, Accept, Content-Type, X-Requested-With")
            if filename.endswith(".ts"):
                response.content_type = "video/mp2t"
            elif filename.endswith(".jpg"):
                response.content_type = "image/jpeg"

            with open(resolved_chunk, "rb") as f:
                return f.read()
        except Exception as e:
            logger.error(f"Error serving chunk: {e}")
            return HTTPError(500, "Error reading chunk")

    def _proxy_nocturnal_eye_api(self, path):
        """Proxy Nocturnal Eye API requests to avoid browser CORS issues"""
        try:
            url = f"http://127.0.0.1:5001/api/{path}"
            params = dict(request.query)
            upstream = requests.get(url, params=params, timeout=10)
            response.status = upstream.status_code
            response.content_type = upstream.headers.get("Content-Type", "application/json")
            return upstream.content
        except Exception as e:
            logger.error(f"Error proxying Nocturnal Eye API {path}: {e}")
            return HTTPError(502, "Nocturnal Eye API unavailable")

    def _proxy_nocturnal_eye_static(self, path):
        """Proxy Nocturnal Eye static files (snapshots, assets)"""
        try:
            url = f"http://127.0.0.1:5001/static/{path}"
            upstream = requests.get(url, stream=True, timeout=10)
            response.status = upstream.status_code
            response.content_type = upstream.headers.get("Content-Type", "application/octet-stream")
            return upstream.content
        except Exception as e:
            logger.error(f"Error proxying Nocturnal Eye static {path}: {e}")
            return HTTPError(502, "Nocturnal Eye static unavailable")

    def __file_upload(self, root: str = "media"):
        try:
            upload_file = request.files.get("file", None)
            if upload_file is not None:
                upload_file.save(root, overwrite=True)
                if "profile_image." in upload_file.filename:
                    img = Image.open(f'{root.strip("/")}/{upload_file.filename}')
                    img.save(f'{root.strip("/")}/favicon.ico')

                return {"file": f'{root.strip("/")}/{upload_file.filename}'}

            raise Exception("No valid file upload")

        except Exception as ex:
            raise HTTPError(status=500, body=f"Error uploading file. {ex}")

    def __routes(self) -> None:
        _ = terrariumUtils.get_translator(self.engine.active_language)

        # Add a 404 page...
        @self.bottle.error(400)
        @self.bottle.error(404)
        @self.bottle.error(500)
        def handle_error(error):
            if request.is_ajax:
                response.status = error.status
                response.content_type = "application/json"
                return json.dumps({"message": error.body})

            response.status = 303
            response.set_header("Location", f"/#{request.path}")
            return

        # Add API including all the CRUD urls
        self.api.routes(self.bottle)

        # Add Authentication API routes
        self.auth_api.routes(self.bottle)

        # Websocket connection
        self.bottle.route("/live/", callback=self.websocket.connect, apply=websocket, name="websocket_connect")

        # Login url
        self.bottle.route("/login/", method="GET", callback=self.__login, apply=self.authenticate(True), name="login")

        # Logout url
        self.bottle.route(
            "/logout/",
            method="POST",
            callback=self.__logout,
            apply=auth_basic(
                self.__clear_authentication,
                _("TerrariumPI") + " " + _("Authentication"),
                _("Authenticate to make any changes"),
            ),
            name="logout",
        )

        # Index page
        self.bottle.route("/", method="GET", callback=self.render_page, apply=self.authenticate(), name="home")

        self.bottle.route("/background", method="GET", callback=self.unsplash_background, apply=self.authenticate())

        # Special case: Svelte main.js|css and robots.txt and favicon.ico
        self.bottle.route(
            r"/<filename:re:(robots\.txt|favicon\.ico|main\.css|main\.js)>",
            method="GET",
            callback=self._static_file_gui,
        )
        # Static files Svelte app
        self.bottle.route(
            "/<root:re:(css|img|js|webfonts)>/<filename:path>", method="GET", callback=self._static_file_gui
        )

        # Nocturnal Eye stream bypass - unauthenticated access to live stream for gecko monitoring
        self.bottle.route(
            "/nocturnal-eye/stream.m3u8",
            method=["GET", "OPTIONS"],
            callback=self._get_nocturnal_eye_stream,
        )

        # Nocturnal Eye stream chunks
        self.bottle.route(
            "/nocturnal-eye/chunks/<filename:path>",
            method=["GET", "OPTIONS"],
            callback=self._get_nocturnal_eye_chunk,
        )

        # Nocturnal Eye API proxy
        self.bottle.route(
            "/nocturnal-eye/api/<path:path>",
            method="GET",
            callback=self._proxy_nocturnal_eye_api,
        )

        # Nocturnal Eye static proxy (snapshots)
        self.bottle.route(
            "/nocturnal-eye/static/<path:path>",
            method="GET",
            callback=self._proxy_nocturnal_eye_static,
        )

        # Other static files
        self.bottle.route(
            "/<root:re:(static|webcam|media|log)>/<filename:path>",
            method="GET",
            callback=self._static_file,
            apply=self.authenticate(),
        )
        self.bottle.route(
            "/<root:re:(media)>/upload/",
            method="POST",
            callback=self.__file_upload,
            apply=self.authenticate(),
            name="file_upload",
        )

    def url_for(self, name: str, **kwargs):
        # First check the webserver for named routes
        try:
            url = self.bottle.get_url(name, **kwargs)
        except RouteBuildError:
            url = "#"

        return url

    def __login(self):
        response.set_cookie(
            "auth", json.dumps(request.auth), secret=self.cookie_secret, **{"max_age": 3600, "path": "/"}
        )
        if request.is_ajax:
            return {"location": self.url_for("home"), "message": "User logged in."}

        redirect(self.url_for("home"))

    def __logout(self):
        response.set_cookie("auth", "[null,null]", secret=self.cookie_secret, **{"max_age": 3600, "path": "/"})
        if request.is_ajax:
            return {"location": self.url_for("home"), "message": "User logged out."}

        redirect(self.url_for("home"))

    def websocket_message(self, message_type, message_data) -> None:
        self.websocket.send_message({"type": message_type, "data": message_data})

    def start(self) -> None:
        # Start the webserver
        logger.info(f'Running webserver at {self.engine.settings["host"]}:{self.engine.settings["port"]}')
        print(
            f'{datetime.datetime.today().strftime("%Y-%m-%d %H:%M:%S,000")} - INFO    - terrariumWebserver    - Running webserver at {self.engine.settings["host"]}:{self.engine.settings["port"]}'
        )

        self.bottle.run(
            host=self.engine.settings["host"],
            port=self.engine.settings["port"],
            server=GeventWebSocketServer,
            debug=True,
            reloader=False,
            quiet=True,
        )

        self.websocket.stop()


class terrariumWebsocket(object):
    def __init__(self, terrariumWebserver) -> None:
        self.webserver = terrariumWebserver
        self.clients = []

    def __authenticated(self, message):
        authenticated = False

        if terrariumUtils.is_true(self.webserver.engine.settings.get("two_fa_enabled", False)):
            return False

        socket_auth = message.get("auth", None)
        if socket_auth != None:
            # Either do a login, or a logout
            if socket_auth == "":
                # Logout!
                authenticated = False

            else:
                try:
                    auth = base64.b64decode(message["auth"]).decode("utf-8").split(":")
                    authenticated = self.webserver.engine.authenticate(auth[0], auth[1])

                except Exception as ex:
                    logger.debug(f"Invalid auth data. Either wrong base64 or strange auth. We can ignore this.: {ex}")

        return authenticated

    def connect(self, socket) -> None:
        _ = terrariumUtils.get_translator(self.webserver.engine.active_language)

        def listen_for_messages(connection) -> None:
            try:
                self.clients.remove(connection)
            except Exception as ex:
                logger.debug(f"Client {connection} was not on the client list when started: {ex}")

            self.clients.append(connection)
            logger.debug(f"Got a new websocket connection from {connection['socket']}")

            while self.webserver.engine.running:
                try:
                    message = connection["messages"].get(timeout=5)
                    connection["socket"].send(json.dumps(message))
                    connection["messages"].task_done()
                except Empty:
                    continue

                except Exception as ex:
                    # Socket connection is lost/closed, stop looping....
                    logger.debug(f"Disconnected {connection['socket']}. Stop listening and remove queue... {ex}")
                    try:
                        self.clients.remove(connection)
                    except Exception as ex:
                        logger.debug(f"Disconnected {connection['socket']} is not in the clients queue... {ex}")

                    break

        connection = {"messages": Queue(), "authenticated": False, "socket": socket}
        authenticated = False
        cookie_authenticated = False

        two_fa_enabled = terrariumUtils.is_true(self.webserver.engine.settings.get("two_fa_enabled", False))
        client_ip = self.webserver._get_client_ip()

        # First try session cookie (2FA-aware)
        session_token = request.get_cookie("session_token")
        if session_token:
            try:
                session = self.webserver.engine.auth.verify_session(session_token, client_ip)
                if session is not None:
                    cookie_authenticated = True
                    # Connection dictionaries can appear in debug logs. Keep the token out of their repr.
                    connection["session_valid"] = lambda: (
                        self.webserver.engine.auth.verify_session(session_token, client_ip) is not None
                    )
            except Exception as ex:
                logger.debug(f"Invalid session token during websocket auth: {ex}")

        # Fallback to (existing) basic auth cookie when 2FA is not enabled
        if not two_fa_enabled and not cookie_authenticated:
            try:
                cookie_data = json.loads(
                    request.get_cookie("auth", secret=self.webserver.cookie_secret) or "[null, null]"
                )
                if cookie_data is not None:
                    cookie_authenticated = self.webserver.engine.authenticate(cookie_data[0], cookie_data[1])
            except Exception as ex:
                logger.debug(f"Invalid cookie data. Either wrong secret or strange auth. We can ignore this. {ex}")

        while self.webserver.engine.running:
            try:
                message = connection["socket"].receive()
            except Exception as ex:
                # Closed websocket connection.
                logger.debug(f"Websocket error receiving messages: {ex}")
                try:
                    self.clients.remove(connection)
                except Exception as ex:
                    logger.debug(f"Clashed client was not in the list of clients {ex}")

                break

            if message is not None:
                message = json.loads(message)

                if "client_init" == message["type"]:
                    authenticated = cookie_authenticated or self.__authenticated(message)
                    if cookie_authenticated:
                        # Reset Cookie login, as it is only valid for first onConnect
                        cookie_authenticated = False

                    if not connection in self.clients:
                        connection["authenticated"] = authenticated
                        logger.debug(f"Starting authenticated socket? {connection['authenticated']}")

                        threading.Thread(target=listen_for_messages, args=(connection,)).start()
                        for door in self.webserver.engine.load_doors():
                            self.send_message({"type": "button", "data": door}, connection)
                    else:
                        self.clients[self.clients.index(connection)]["authenticated"] = authenticated

                    if self.webserver.engine.update_available:
                        self.send_message(
                            {
                                "type": "softwareupdate",
                                "data": {
                                    "title": _("Software Update"),
                                    "message": '<a href="https://github.com/theyosh/TerrariumPI/releases" target="_blank" rel="noopener">'
                                    + _("A new version ({version}) is available!").format(
                                        version=self.webserver.engine.latest_version
                                    )
                                    + "</a>",
                                },
                            },
                            connection,
                        )

                elif "load_dashboard" == message["type"]:
                    self.send_message({"type": "systemstats", "data": self.webserver.engine.system_stats()}, connection)
                    self.send_message(
                        {"type": "power_usage_water_flow", "data": self.webserver.engine.get_power_usage_water_flow()},
                        connection,
                    )

                    for sensor_type, avg_data in self.webserver.engine.sensor_averages.items():
                        avg_data["id"] = sensor_type
                        self.send_message({"type": "sensor", "data": avg_data}, connection)

    def send_message(self, message, connection=None) -> None:
        # Get all the connected websockets (get a copy of the list, as we could delete entries and change the list length during the loop)
        clients = self.clients
        # Loop over all the clients
        for client in clients:
            if connection is None or connection == client:
                outgoing = message
                if message["type"] == "logline":
                    if client.get("session_valid") and client["authenticated"]:
                        client["authenticated"] = client["session_valid"]()
                    if not client["authenticated"]:
                        # Keep only date and type for the web indicators.
                        outgoing = {**message, "data": message["data"][:36].strip()}

                client["messages"].put(outgoing)
            # If more then 50 messages in queue, looks like connection is gone and remove the queue from the list
            if client["messages"].qsize() > 50:
                logger.debug(
                    f"Lost connection.... should not happen anymore. {len(self.clients)} - {client['messages'].qsize()} - {client}"
                )
                try:
                    self.clients.remove(client)
                except Exception as ex:
                    logger.debug(f"Client {client} was not on the client list anymore: {ex}")

        logger.debug(f"Websocket message {message} is send to {len(self.clients)} clients")

    def stop(self) -> None:
        self.send_message({"type": "shutdown", "data": True})
