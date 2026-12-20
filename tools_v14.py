"""Mac Control MCP v1.4 - Smart Tools
screenshot_grid: Screenshot with coordinate grid overlay for precise clicking.
find_text: OCR-based text finder using macOS Vision framework.
"""
import subprocess, os, base64, tempfile, time, json
from tools_v13 import RETINA_SCALE


def screenshot_grid(spacing=200):
    """Take screenshot with pixel coordinate grid overlay.
    Red lines every `spacing` pixels with coordinate labels.
    Returns base64 PNG image."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return {"error": "Pillow not installed. Run: pip3 install Pillow"}

    if spacing is None:
        spacing = 200
    try:
        spacing = int(spacing)
    except (TypeError, ValueError):
        spacing = 200
    spacing = max(50, min(500, spacing))

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        path = f.name
    out_path = path + "_grid.png"
    try:
        r = subprocess.run(["screencapture", "-x", path], capture_output=True, timeout=10)
        if r.returncode != 0:
            return {"error": "screencapture failed"}
        if not os.path.exists(path) or os.path.getsize(path) < 100:
            return {"error": "Screenshot empty"}

        img = Image.open(path).convert("RGBA")
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        w, h = img.size

        try:
            font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 16)
        except Exception:
            font = ImageFont.load_default()

        line_color = (255, 50, 50, 140)
        text_bg = (0, 0, 0, 160)
        text_fg = (255, 255, 255, 255)

        for x in range(0, w, spacing):
            draw.line([(x, 0), (x, h)], fill=line_color, width=1)
            label = str(x)
            bbox = font.getbbox(label)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            draw.rectangle([x + 1, 1, x + tw + 5, th + 5], fill=text_bg)
            draw.text((x + 3, 2), label, fill=text_fg, font=font)

        for y in range(0, h, spacing):
            draw.line([(0, y), (w, y)], fill=line_color, width=1)
            label = str(y)
            bbox = font.getbbox(label)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            draw.rectangle([1, y + 1, tw + 5, y + th + 5], fill=text_bg)
            draw.text((3, y + 2), label, fill=text_fg, font=font)

        result = Image.alpha_composite(img, overlay).convert("RGB")
        result.save(out_path, "PNG")

        with open(out_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        return {"type": "image", "data": b64, "mimeType": "image/png"}
    except Exception as e:
        return {"error": "Grid failed: {}".format(e)}
    finally:
        for p in [path, out_path]:
            try:
                if os.path.exists(p):
                    os.unlink(p)
            except Exception:
                pass


def find_text(query):
    """Find text on screen using macOS Vision OCR.
    Returns pixel coordinates (screenshot space) for use with click_scaled."""
    if not query or not isinstance(query, str):
        return "query is required"
    query = query.strip()
    if not query:
        return "query cannot be empty"

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        path = f.name
    try:
        r = subprocess.run(["screencapture", "-x", path], capture_output=True, timeout=10)
        if r.returncode != 0:
            return "screencapture failed"
        if not os.path.exists(path) or os.path.getsize(path) < 100:
            return "Screenshot empty"

        try:
            import Vision
            from Quartz import CGImageSourceCreateWithURL, CGImageSourceCreateImageAtIndex
            from Quartz import CGImageGetWidth, CGImageGetHeight
            from Foundation import NSURL, NSDictionary
        except ImportError:
            return ("Error: pyobjc not installed. Run: "
                    "pip3 install pyobjc-framework-Vision pyobjc-framework-Quartz")

        url = NSURL.fileURLWithPath_(path)
        source = CGImageSourceCreateWithURL(url, None)
        if not source:
            return "Failed to load screenshot for OCR"
        cg_image = CGImageSourceCreateImageAtIndex(source, 0, None)
        if not cg_image:
            return "Failed to create CGImage"

        img_w = CGImageGetWidth(cg_image)
        img_h = CGImageGetHeight(cg_image)

        req = Vision.VNRecognizeTextRequest.alloc().init()
        req.setRecognitionLanguages_(["zh-Hans", "zh-Hant", "en"])
        req.setUsesLanguageCorrection_(True)
        # Use accurate recognition level
        try:
            req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        except Exception:
            req.setRecognitionLevel_(0)  # 0 = accurate in older macOS

        handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(
            cg_image, {}
        )
        success, error = handler.performRequests_error_([req], None)
        if not success:
            return "OCR failed: {}".format(error)

        results = req.results()
        if not results:
            return "No text detected on screen"

        # Debug: collect all detected text for troubleshooting
        all_texts = []
        matches = []
        query_lower = query.lower()
        for obs in results:
            candidates = obs.topCandidates_(1)
            if not candidates:
                continue
            text = candidates[0].string()
            all_texts.append(text)
            if query_lower in text.lower():
                box = obs.boundingBox()
                # Vision: origin=bottom-left, normalized 0..1
                # Convert to pixel coords, origin=top-left
                cx = int((box.origin.x + box.size.width / 2) * img_w)
                cy = int((1.0 - box.origin.y - box.size.height / 2) * img_h)
                x1 = int(box.origin.x * img_w)
                y1 = int((1.0 - box.origin.y - box.size.height) * img_h)
                x2 = int((box.origin.x + box.size.width) * img_w)
                y2 = int((1.0 - box.origin.y) * img_h)
                matches.append({
                    "text": text,
                    "cx": cx, "cy": cy,
                    "x1": x1, "y1": y1, "x2": x2, "y2": y2
                })

        if not matches:
            # Show what WAS detected so we can debug
            sample = all_texts[:15]
            return "Text {} not found. OCR detected {} items, sample: {}".format(
                query, len(all_texts), " | ".join(sample) if sample else "(none)"
            )

        lines = ["Found {} match(es) for {}:".format(len(matches), query)]
        for i, m in enumerate(matches):
            lines.append(
                "  {}. {} center=({},{}) box=({},{},{},{})".format(
                    i + 1, m["text"], m["cx"], m["cy"],
                    m["x1"], m["y1"], m["x2"], m["y2"]
                )
            )
        lines.append("Coordinates are screenshot pixels. Use with click_scaled.")
        return "\n".join(lines)
    except Exception as e:
        return "find_text error: {}".format(e)
    finally:
        try:
            if os.path.exists(path):
                os.unlink(path)
        except Exception:
            pass
