import rez

import sys
import os
import getopt

from io import BytesIO

# Character Format Information
#
# Best Guess
# 2 bytes - ? can be 0x0002, 0x0003, 0xFFFF
# 2 bytes - ? tends to be 0x0009 or 0x000A or 0x000C, 9, 10, 12 which are common font sizes
# 2 bytes - 0,1,2,3,4
# 2 bytes - ? same as font size
# 2 bytes - ? tends to be 0x0003


class FInf:

    def get(self, fileName):
        fontInfos = []

        finfResources = rez.get(fileName, 'FInf')

        for res in finfResources:
            f = BytesIO(res.data)
            while f.tell() < len(res.data):
                A = int.from_bytes(f.read(2), 'big')
                SIZE = int.from_bytes(f.read(2), 'big')
                C = int.from_bytes(f.read(2), 'big')
                D = int.from_bytes(f.read(2), 'big')
                E = int.from_bytes(f.read(2), 'big')

                style = {'SIZE': SIZE}

                if A == 4:
                    style['FONT'] = 'Courier'

                if C & 1 != 0:
                    style['BOLD'] = True

                if C & 2 != 0:
                    style['ITALIC'] = True

                if C & 4 != 0:
                    style['UNDERLINED'] = True

                if C & 8 != 0:
                    style['OUTLINED'] = True

                if C & 16 != 0:
                    style['SHADOWED'] = True

                if C & 32 != 0:
                    style['CONDENSED'] = True

                if C & 32 != 0:
                    style['EXTENDED'] = True

                fontInfos.append(style)

        return fontInfos
