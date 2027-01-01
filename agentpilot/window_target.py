"""Explicit macOS window enumeration and in-memory snapshot capture."""
import io
import sys


def windows():
    if sys.platform != 'darwin': raise ValueError('Window selection is available on macOS only.')
    try:
        import Quartz
        rows = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID)
        if rows is None: raise ValueError('Window list is unavailable.')
        result = []
        for item in rows:
            try:
                window_id, pid = int(item['kCGWindowNumber']), int(item['kCGWindowOwnerPID'])
                bounds = item['kCGWindowBounds']; width, height = int(bounds['Width']), int(bounds['Height'])
                owner, title = str(item.get('kCGWindowOwnerName', '')), str(item.get('kCGWindowName', ''))
                if int(item.get('kCGWindowLayer', 0)) != 0 or float(item.get('kCGWindowAlpha', 1)) <= 0 or not title or not owner or not 100 <= width <= 20000 or not 80 <= height <= 20000 or width * height > 40_000_000: continue
                if window_id <= 0 or pid <= 0 or len(owner) > 150 or len(title) > 300: continue
                result.append({'window_id': window_id, 'pid': pid, 'owner': owner, 'title': title, 'width': width, 'height': height})
                if len(result) >= 100: break
            except (KeyError, TypeError, ValueError, OverflowError): continue
        return result
    except ImportError as exc: raise ValueError('The optional macOS desktop dependencies are not installed.') from exc


def identity(item):
    return (item['window_id'], item['pid'], item['owner'], item['title'])


def capture_window(expected):
    """Capture one still-matching window; never fall back to the full desktop."""
    matches = [item for item in windows() if identity(item) == identity(expected)]
    if len(matches) != 1: raise ValueError('The selected window changed or closed. Choose it again.')
    try:
        import Quartz
        from PIL import Image
        image = Quartz.CGWindowListCreateImage(Quartz.CGRectNull, Quartz.kCGWindowListOptionIncludingWindow,
                                               expected['window_id'], Quartz.kCGWindowImageBoundsIgnoreFraming)
        if not image: raise ValueError('The selected window could not be captured.')
        width, height = Quartz.CGImageGetWidth(image), Quartz.CGImageGetHeight(image)
        if not 0 < width <= 20000 or not 0 < height <= 20000 or width * height > 40_000_000: raise ValueError('The selected window is too large.')
        data = Quartz.CFDataCreateMutable(None, 0)
        destination = Quartz.CGImageDestinationCreateWithData(data, 'public.png', 1, None)
        if not destination: raise ValueError('Unable to encode the window snapshot.')
        Quartz.CGImageDestinationAddImage(destination, image, None)
        if not Quartz.CGImageDestinationFinalize(destination): raise ValueError('Unable to encode the window snapshot.')
        encoded = bytes(data)
        if len(encoded) > 20_000_000: raise ValueError('The selected window image is too large.')
        with Image.open(io.BytesIO(encoded)) as original:
            result = original.convert('RGB')
            result.thumbnail((1280, 1280))
            output = io.BytesIO(); result.save(output, format='PNG'); png = output.getvalue()
        if len(png) > 8_000_000: raise ValueError('The window snapshot is too large.')
        if len([item for item in windows() if identity(item) == identity(expected)]) != 1:
            raise ValueError('The selected window changed during capture. Choose it again.')
        return png
    except (ImportError, AttributeError) as exc: raise ValueError('This macOS window capture API is unavailable.') from exc
