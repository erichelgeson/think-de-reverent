# Parse correctly using Resource fork
import sys
import os
import getopt

import pagedirectory
import compressiontokens
import packbits

from io import BytesIO

compressionTokens = bytearray()


def readStruct(data):
    print('reading struct at offset {}'.format(data.tell()))

    unknown = int.from_bytes(data.read(2), 'big')
    stringCount = unknown

    if unknown > 128:
        stringCount = int.from_bytes(data.read(2), 'big')
    # else:
    #    unknown2 = int.from_bytes(data.read(2), 'big')

    print('unknown {} count {}'.format(unknown, stringCount))
    for i in range(0, stringCount):
        print('reading string {}'.format(i))
        unknown2 = int.from_bytes(data.read(2), 'big')
        ycoord = int.from_bytes(data.read(2), 'big')
        xcoord = int.from_bytes(data.read(2), 'big')
        s = readSimpleString(data)
        print('{} : {} : {}'.format(xcoord, ycoord, s))


def readSimpleString(data):
    byteLen = int.from_bytes(data.read(2), 'big')
    s = bytearray()

    for i in range(0, byteLen):
        s += data.read(1)

    # Strings are padded
    if byteLen % 2 is not 0:
        data.read(1)

    return s.decode('mac_roman')


def readPage(data):
    titleOffset = 6
    data.seek(titleOffset)
    pageTitle = readSimpleString(data)
    print('offset {}'.format(data.tell()))
    readStruct(data)

    print(pageTitle)


def extractPage(inputFile, pageOffset, pageEnd):
    print('Page Offset {:02X}'.format(pageOffset))
    file = open(inputFile, 'rb')
    file.seek(pageOffset)

    data = file.read(pageEnd - pageOffset)
    # print(packbits.decode(data))
    file.close()

    readPage(BytesIO(data))

    sys.exit(0)


def extractFile(inputFile):
    pageDir = pagedirectory.PageDirectory()
    global compressionTokens
    compressionTokens = compressiontokens.CompressionTokens().get(inputFile)

    pages = pageDir.get(inputFile)
    for i in range(0, len(pages)):
        if i < len(pages) - 1:
            extractPage(inputFile, pages[i], pages[i+1])


def usage():
    print("think-dr.py -i <inputfile> -o <outputfile>")


def main(argv):
    print("Think De Reverent")
    print("=================")

    try:
        opts, args = getopt.getopt(argv, "hi:o", ["ifile=", "ofile="])
    except getopt.GetoptError:
        usage()
        sys.exit(2)

    inputfile = None

    for opt, arg in opts:
        if opt == '-h':
            usage()
            sys.exit()
        elif opt in ("-i", "--ifile"):
            inputfile = arg
        elif opt in ("-o", "--ofile"):
            outputfile = arg

    if inputfile is None:
        print("Input file must be specified")
        sys.exit(2)

    print("Input file : {}".format(inputfile))

    extractFile(inputfile)


if __name__ == "__main__":
    main(sys.argv[1:])
