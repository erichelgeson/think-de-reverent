import rez

import sys
import os
import getopt

import macresources
import struct

class PageDirectory:

    def get(self, fileName):        
        pageDirectoryResources = rez.get(fileName, 'PgDr')
        for res in pageDirectoryResources:
            pageDirectory = struct.unpack('>' + 'I'*(len(res.data) >> 2), res.data)   
            return pageDirectory
