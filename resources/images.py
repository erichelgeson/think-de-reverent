import rez
import os
import shutil
import command
from PIL import Image
from io import BytesIO

import base64
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pict1
import pict2png

import io
import rsrcfork

class ImageProvider:

    def __init__(self, resourceBytes):
        self.resourceBytes = resourceBytes
        self._pict_resources = None
        if resourceBytes:
            try:
                rf = rsrcfork.ResourceFile(io.BytesIO(resourceBytes))
                if b'PICT' in rf:
                    self._pict_resources = rf[b'PICT']
            except Exception:
                self._pict_resources = None

    def _extract_text_from_pict(self, data):
        """Extract text content from vector PICTs that can't be converted to images.

        Returns a list of text strings found in the PICT, or None if not enough text found.
        """
        import re

        text_parts = []
        current_text = b''

        for byte in data:
            if 0x20 <= byte <= 0x7E:  # Printable ASCII
                current_text += bytes([byte])
            else:
                if len(current_text) > 3:  # Keep strings longer than 3 chars
                    text_parts.append(current_text.decode('ascii', errors='replace'))
                current_text = b''

        if len(current_text) > 3:
            text_parts.append(current_text.decode('ascii', errors='replace'))

        # Only return text if we found substantial content (not just a few fragments)
        total_text = ''.join(text_parts)
        if len(total_text) > 50:  # At least 50 characters of readable text
            # Clean up each text part - strip leading/trailing junk characters
            # PICT drawing commands often prepend positioning bytes that appear as
            # short strings of numbers, punctuation, or single capital letters
            cleaned_parts = []
            for part in text_parts:
                # Strip leading chars that look like PICT position markers:
                # - Numbers followed by spaces (position offsets)
                # - Short punctuation sequences
                # Be careful not to strip real words that start with capital letters
                clean = re.sub(r'^[0-9+*@?!<>]{1,5}(?=\s|[A-Za-z])', '', part)
                clean = clean.lstrip('+*@?!<>')
                # Only keep parts that have meaningful content
                if clean.strip():
                    cleaned_parts.append(clean)
            return cleaned_parts
        return None

    def getImageData(self, index):
        if self._pict_resources is not None:
            res = self._pict_resources.get(index)
            data = res.data if res is not None else None
        else:
            data = rez.getFromByteArray(self.resourceBytes, 'PICT', index)
        if data is None:
            return None

        # Try deark first
        imageData = command.Command('deark -tostdout -noinfo -nowarn -fromstdin 2>/dev/null').run(data)

        # Fall back to ImageMagick if deark fails or produces no output
        if not imageData or len(imageData) == 0:
            imageData = command.Command('convert pict:- png:- 2>/dev/null').run(data)

        if not imageData or len(imageData) == 0:
            # Try our custom PICT v1 renderer for simple vector PICTs
            try:
                img = pict1.render_pict(data)
                if img:
                    img_buffer = BytesIO()
                    img.save(img_buffer, format='PNG')
                    img_buffer.seek(0)
                    imageData = img_buffer.read()
                    width, height = img.size
                    encoded_str = base64.b64encode(imageData).decode('utf-8')
                    return {'base64': encoded_str, 'width': width, 'height': height, 'type': 'image'}
            except Exception as e:
                # pict1 renderer failed, try pict2png
                pass

        if not imageData or len(imageData) == 0:
            # Try pict2png.py - more complete PICT v1/v2 parser
            try:
                fp = BytesIO(data)
                reader = pict2png.PICTReader(fp)
                parser = pict2png.PICTParser(reader, verbose=False)
                img = parser.parse()
                if img:
                    img_buffer = BytesIO()
                    img.save(img_buffer, format='PNG')
                    img_buffer.seek(0)
                    imageData = img_buffer.read()
                    width, height = img.size
                    encoded_str = base64.b64encode(imageData).decode('utf-8')
                    return {'base64': encoded_str, 'width': width, 'height': height, 'type': 'image'}
            except Exception as e:
                # pict2png parser failed, fall back to text extraction
                pass

        if not imageData or len(imageData) == 0:
            # Last resort: extract text from vector PICT
            text_parts = self._extract_text_from_pict(data)
            if text_parts:
                # Return text content as a special type
                return {'text': '\n'.join(text_parts), 'type': 'vector_text'}
            return None

        bytes_obj = bytes(imageData)

        # Encode the bytes object to Base64
        encoded_bytes = base64.b64encode(bytes_obj)

        # Convert the encoded bytes to a string
        encoded_str = encoded_bytes.decode('utf-8')

        try:
            img_file = BytesIO(imageData)
            # Open the image
            img = Image.open(img_file)
            # Get the dimensions
            width, height = img.size
            img.close()

            return {'base64': encoded_str, 'width': width, 'height': height, 'type': 'image'}

        except:
            print(f'Failed to convert image')
            return None