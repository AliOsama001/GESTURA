import binascii
import errno
import hashlib
import socket
import time

import config

WS_GUID = b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11'


def _would_block(exc):
    if not exc.args:
        return False
    code = exc.args[0]
    if isinstance(code, int):
        return code in (errno.EAGAIN, 11)
    return code in ('EAGAIN', 'EWOULDBLOCK')


# WebSocket client frames are allowed to be idle between commands; the
# browser heartbeat arrives every 100 ms, so this only reaps dead connections.
CLIENT_IDLE_TIMEOUT_MS = 5000


class _Client:
    def __init__(self, sock):
        self.sock = sock
        self.rx = bytearray()
        self.tx = bytearray()
        self.state = 'http'
        self.close_after_tx = False
        self.last_activity_ms = time.ticks_ms()


# HTTP + WebSocket server for the browser control page.
#
#   GET /     -> index.html from the device filesystem
#   GET /ws   -> WebSocket; the page sends text "left,right"
#                (for example "60,60", "-60,60", "0,0")
#
# The handlers only store the newest command. The main loop asks for it
# with read() and is the only place that touches the motors.
# poll() must be called regularly from the main loop.
class WebServer:
    def __init__(self):
        self.sock = None
        self.clients = []
        self.html = b''
        self.latest_left = 0
        self.latest_right = 0
        self.has_new = False
        self.ever_received = False
        self.last_packet_ms = 0

    def init(self):
        try:
            with open('web/index.html', 'rb') as f:
                self.html = f.read()
        except OSError as exc:
            print('web: could not read web/index.html:', exc)
            self.html = b'<html><body>index.html missing</body></html>'

        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(('0.0.0.0', 80))
            self.sock.listen(4)
            self.sock.setblocking(False)
        except OSError as exc:
            print('web: server init failed:', exc)
            self.sock = None
            return False

        print('web: page http://192.168.4.1')
        return True

    def read(self):
        """Return the newest (left, right) command, or None."""
        if not self.has_new:
            return None
        self.has_new = False
        return (self.latest_left, self.latest_right)

    def connected(self):
        """True if a command arrived within LINK_TIMEOUT_MS."""
        if not self.ever_received:
            return False
        age = time.ticks_diff(time.ticks_ms(), self.last_packet_ms)
        return age < config.LINK_TIMEOUT_MS

    def poll(self):
        if self.sock is None:
            return

        while True:
            try:
                conn, _addr = self.sock.accept()
            except OSError as exc:
                if not _would_block(exc):
                    print('web: accept failed:', exc)
                break
            if conn is None:
                break
            conn.setblocking(False)
            self.clients.append(_Client(conn))

        index = 0
        while index < len(self.clients):
            client = self.clients[index]
            if self._service(client):
                index += 1
            else:
                try:
                    client.sock.close()
                except OSError:
                    pass
                del self.clients[index]

    def _service(self, client):
        if not client.close_after_tx:
            try:
                data = client.sock.recv(512)
            except OSError as exc:
                if not _would_block(exc):
                    return False
                data = None
            if data == b'':
                return False
            if data:
                client.rx.extend(data)
                client.last_activity_ms = time.ticks_ms()
                if len(client.rx) > 2048 and client.state == 'http':
                    return False

        if client.state == 'http':
            if not self._handle_http(client):
                return False
        if client.state == 'ws' and not client.close_after_tx:
            self._handle_frames(client)

        if not self._flush(client):
            return False
        if client.close_after_tx and not client.tx:
            return False
        if time.ticks_diff(
                time.ticks_ms(), client.last_activity_ms) >= CLIENT_IDLE_TIMEOUT_MS:
            return False
        return True

    def _flush(self, client):
        if not client.tx:
            return True
        try:
            sent = client.sock.send(client.tx)
        except OSError as exc:
            if _would_block(exc):
                return True
            return False
        if not sent:
            return False
        client.tx = client.tx[sent:]
        client.last_activity_ms = time.ticks_ms()
        return True

    def _handle_http(self, client):
        if client.rx.find(b'\r\n\r\n') < 0:
            return True

        end = client.rx.find(b'\r\n\r\n')
        head = bytes(client.rx[:end])
        client.rx = client.rx[end + 4:]

        lines = head.split(b'\r\n')
        if not lines:
            self._queue_error(client, b'400 Bad Request')
            return True
        parts = lines[0].split(b' ')
        if len(parts) < 2:
            self._queue_error(client, b'400 Bad Request')
            return True

        method = parts[0]
        path = parts[1].split(b'?')[0]
        if method != b'GET':
            self._queue_error(client, b'405 Method Not Allowed')
            return True

        if path == b'/':
            header = (
                'HTTP/1.1 200 OK\r\n'
                'Content-Type: text/html\r\n'
                'Cache-Control: no-store\r\n'
                'Content-Length: %d\r\n'
                'Connection: close\r\n\r\n' % len(self.html)
            ).encode()
            client.tx.extend(header)
            client.tx.extend(self.html)
            client.state = 'closing'
            client.close_after_tx = True
            return True

        if path == b'/ws':
            key = None
            for line in lines[1:]:
                if line.lower().startswith(b'sec-websocket-key:'):
                    key = line.split(b':', 1)[1].strip()
                    break
            if key is None:
                self._queue_error(client, b'400 Bad Request')
                return True

            accept = binascii.b2a_base64(
                hashlib.sha1(key + WS_GUID).digest()
            ).strip()
            response = (
                b'HTTP/1.1 101 Switching Protocols\r\n'
                b'Upgrade: websocket\r\n'
                b'Connection: Upgrade\r\n'
                b'Sec-WebSocket-Accept: ' + accept + b'\r\n\r\n'
            )
            client.tx.extend(response)
            client.state = 'ws'
            return True

        self._queue_error(client, b'404 Not Found')
        return True

    def _queue_error(self, client, status):
        body = status
        header = (
            'HTTP/1.1 %s\r\n'
            'Content-Type: text/plain\r\n'
            'Content-Length: %d\r\n'
            'Connection: close\r\n\r\n' % (status.decode(), len(body))
        ).encode()
        client.tx.extend(header)
        client.tx.extend(body)
        client.state = 'closing'
        client.close_after_tx = True

    def _handle_frames(self, client):
        rx = client.rx
        while len(rx) >= 2:
            b0 = rx[0]
            b1 = rx[1]
            opcode = b0 & 0x0F
            masked = (b1 & 0x80) != 0
            length = b1 & 0x7F
            pos = 2

            if length == 126:
                if len(rx) < 4:
                    return
                length = (rx[2] << 8) | rx[3]
                pos = 4
            elif length == 127:
                self._close_ws(client, 1009)
                return

            if length > 64:
                self._close_ws(client, 1009)
                return

            if masked:
                if len(rx) < pos + 4:
                    return
                mask = rx[pos:pos + 4]
                pos += 4
            else:
                mask = None

            total = pos + length
            if len(rx) < total:
                return

            payload = rx[pos:total]
            if mask is not None:
                out = bytearray(length)
                for i in range(length):
                    out[i] = payload[i] ^ mask[i & 3]
                payload = bytes(out)
            else:
                payload = bytes(payload)
            client.rx = rx[total:]
            rx = client.rx

            if opcode == 0x1:          # text frame
                try:
                    self._store_command(payload.decode())
                except Exception:
                    pass
            elif opcode == 0x9:        # ping -> pong
                self._queue_frame(client, 0xA, payload)
            elif opcode == 0x8:        # close
                self._queue_frame(client, 0x8, payload[:2])
                client.close_after_tx = True
                return
            # ignore pong (0xA), binary (0x2), continuation (0x0)

    def _close_ws(self, client, code):
        payload = bytes([(code >> 8) & 0xFF, code & 0xFF])
        self._queue_frame(client, 0x8, payload)
        client.close_after_tx = True

    def _queue_frame(self, client, opcode, payload):
        n = len(payload)
        if n < 126:
            client.tx.append(0x80 | opcode)
            client.tx.append(n)
        else:
            client.tx.extend(bytes([
                0x80 | opcode, 126,
                (n >> 8) & 0xFF, n & 0xFF,
            ]))
        client.tx.extend(payload)

    def _store_command(self, text):
        parts = text.split(',')
        if len(parts) != 2:
            return
        try:
            left = int(parts[0])
            right = int(parts[1])
        except ValueError:
            return

        if left > 100:
            left = 100
        elif left < -100:
            left = -100
        if right > 100:
            right = 100
        elif right < -100:
            right = -100

        self.latest_left = left
        self.latest_right = right
        self.has_new = True
        self.ever_received = True
        self.last_packet_ms = time.ticks_ms()
