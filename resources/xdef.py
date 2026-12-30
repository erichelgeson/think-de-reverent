import io
import rsrcfork
from io import BytesIO

# Stores the names of the pages (xdef resources)


class XDef:

    def get(self, resourceBytes):
        pages = {}

        rf = rsrcfork.ResourceFile(io.BytesIO(resourceBytes))
        if b'xdef' not in rf:
            return pages

        for res_id in sorted(rf[b'xdef'].keys()):
            data = rf[b'xdef'][res_id].data
            if not data:
                continue

            f = BytesIO(data)
            _unknown = int.from_bytes(f.read(2), 'big')
            while f.tell() + 3 <= len(data):
                pageNumber = int.from_bytes(f.read(2), 'big')
                pageNameLengthBytes = int.from_bytes(f.read(1), 'big')
                pageName = f.read(pageNameLengthBytes).decode('mac_roman')
                if pageNameLengthBytes % 2 == 0:
                    f.read(1)
                pages[pageNumber] = pageName

        return pages
