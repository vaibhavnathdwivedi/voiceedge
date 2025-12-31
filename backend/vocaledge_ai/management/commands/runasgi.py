from django.core.management.base import BaseCommand
from daphne.endpoints import build_endpoint_description_strings
from daphne.endpoints import Endpoint
from daphne.http_protocol import HTTPFactory
from daphne.server import Server
from daphne.ws_protocol import WebSocketFactory
from django.conf import settings
import asyncio


class Command(BaseCommand):
    help = 'Runs ASGI server with Daphne'

    def add_arguments(self, parser):
        parser.add_argument('--host', default='0.0.0.0', help='Host to bind to')
        parser.add_argument('--port', type=int, default=8000, help='Port to bind to')

    def handle(self, *args, **options):
        host = options['host']
        port = options['port']
        
        self.stdout.write(f"Starting ASGI server on {host}:{port}")
        
        # Build the application
        application = self.get_application()
        
        # Create server
        server = Server(
            application=application,
            endpoints=[Endpoint(host=host, port=port)],
            signal_handlers=True,
        )
        
        # Run the server
        asyncio.run(server.run())

    def get_application(self):
        """
        Get the ASGI application
        """
        from vocaledge_ai.asgi import application
        return application
