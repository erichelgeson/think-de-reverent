import rez

import sys
import os
import getopt


class PageDirectory:

    def read(self, filename):
        filelength = os.stat(filename).st_size

        with open(filename, "rb") as f:
            tokens = []
            offset = 2
            while (offset < filelength):
                pageOffset = int.from_bytes(f.read(4), 'big')
                tokens.append(pageOffset)
                offset += 4

        return tokens

    def get(self, fileName):
        rez.dumpResource(fileName, 'PgDr')
        pageDirectory = self.read(os.path.join('PgDr', 'PgDr.128'))
        rez.clearResource('PgDr')
        return pageDirectory
