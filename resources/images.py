import rez
import os
import shutil
import command
from PIL import Image
from io import BytesIO

import base64

class ImageProvider:

    def __init__(self, resourceBytes):
        self.resourceBytes = resourceBytes

    def getImageData(self, index):
        data = rez.getFromByteArray(self.resourceBytes, 'PICT', index)
        if data is None:
            return None

        # Try deark first
        imageData = command.Command('deark -tostdout -noinfo -nowarn -fromstdin 2>/dev/null').run(data)

        # Fall back to ImageMagick if deark fails or produces no output
        if not imageData or len(imageData) == 0:
            imageData = command.Command('convert pict:- png:- 2>/dev/null').run(data)

        if not imageData or len(imageData) == 0:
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

            return { 'base64': encoded_str, 'width' : width, 'height': height}

        except:
            print(f'Failed to convert image')
            return None