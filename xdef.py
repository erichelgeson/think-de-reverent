import rez

import sys
import os
import getopt

from io import BytesIO

# Stores the names of the pages


class XDef:

    def get(self, fileName):
        pages = {}

        xdefResources = rez.get(fileName, 'xdef')
        for res in xdefResources:
            f = BytesIO(res.data)
            unknown = int.from_bytes(f.read(2), 'big')
            while f.tell() < len(res.data):
                pageNumber = int.from_bytes(f.read(2), 'big')
                pageNameLengthBytes = int.from_bytes(f.read(1), 'big')
                pageName = f.read(pageNameLengthBytes).decode('mac_roman')
                # print('addr {:2X} page num {} page bytes {}'.format(
                #   f.tell(), pageNumber, pageNameLengthBytes))
                if pageNameLengthBytes % 2 == 0:
                    f.read(1)
                pages[pageNumber] = pageName

        return pages
