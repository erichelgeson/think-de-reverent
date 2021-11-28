# Parse correctly using Resource fork
import sys
import os
import getopt

import pagedirectory
import compressiontokens
import images

import packbits

import domonic

from io import BytesIO

compressionTokens = []
imageProvider = ''
currentDestinationFolder = ''

site = ''

styleMap = {
    0: ['bold'],
    1: [],
    2: [],
    3: ['bold'],
    4: ['bold', 'h1'],
    5: [],
    6: ['italic'],
    7: ['monospace'],
    8: []
}


def isBold(styleIndex):
    global styleMap
    return 'bold' in styleMap[styleIndex]


def isItalic(styleIndex):
    global styleMap
    return 'italic' in styleMap[styleIndex]


def isMonospace(styleIndex):
    global styleMap
    return 'monospace' in styleMap[styleIndex]


def isHeading1(styleIndex):
    global styleMap
    return 'h1' in styleMap[styleIndex]


def getTextElementFromAsset(asset):
    global site
    text = site.createTextNode(asset['TEXT'])
    style = asset['STYLE']
    element = text

    if isBold(style):
        b = site.createElement('b')
        b.append(element)
        element = b

    if isItalic(style):
        i = site.createElement('i')
        i.append(element)
        element = i

    if isHeading1(style):
        i = site.createElement('h1')
        i.append(element)
        element = i

    if isMonospace(style):
        span = site.createElement('span')
        span.append(element)
        element = span
        element.style.fontFamily = 'courier'

    return element


def getImageElementFromAsset(asset):
    imageIndex = asset['IMAGE']

    global site
    global imageProvider
    global currentDestinationFolder

    imagePath = imageProvider.generateAndReturnPath(
        currentDestinationFolder, imageIndex)

    imageNode = domonic.img(_src=imagePath)

    return imageNode


def readStruct(data):
    global site
    global currentDestinationFolder
    site = domonic.html()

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
        assets = readComplexString(data)

        paragraph = site.createElement('p')
        paragraph.style.paddingLeft = '{}px'.format(xcoord)

        for asset in assets:
            if 'TEXT' in asset:
                paragraph.append(getTextElementFromAsset(asset))
            if 'IMAGE' in asset:
                paragraph.append(getImageElementFromAsset(asset))

        site.append(paragraph)

        print('{} : {} : {}'.format(xcoord, ycoord, asset))

    with open(os.path.join(currentDestinationFolder, 'index.html'), 'w') as f2:
        f2.write(site.toString())


def readComplexString(f):
    print('Reading complex string at offset {:02X}'.format(f.tell()))

    output = []

    global compressionTokens

    byteLen = int.from_bytes(f.read(2), 'big')

    if byteLen == 0:
        return ''

    bytearr = bytearray()

    bytesRead = 0
    currentStyle = 0

    nextByteIsLiteral = False
    nextTokenModifier = None

    while (bytesRead < byteLen):
        b = f.read(1)
        bytesRead += 1

        if b >= b'\xf0' and b <= b'\xfe':
            nextTokenModifier = b
        elif b == b'\x00':
            # If we land on a null don't assume there is more to read
            if bytesRead == byteLen:
                break

            tokenId = int.from_bytes(f.read(1), 'big')
            bytesRead += 1

            print('{} {}'.format(bytearr, tokenId))

            if nextTokenModifier == b'\xf0':
                output.append({'IMAGE': tokenId})
            elif tokenId < len(compressionTokens):
                tokenString = compressionTokens[tokenId]
                if nextTokenModifier == b'\xfb':
                    tokenString = tokenString.capitalize() + ' '
                elif nextTokenModifier == b'\xfc':
                    tokenString = tokenString.capitalize()
                elif nextTokenModifier == b'\xfd':
                    tokenString = tokenString + ' '
                elif nextTokenModifier == b'\xfe':
                    tokenString = ' ' + tokenString

                token = bytes(tokenString, 'mac_roman')
                bytearr += token
            else:
                print('Couldnt interpret string value {}'.format(tokenId))
        elif b >= b'\xc1' and b <= b'\xc8':
            if len(bytearr) > 0:
                output.append({'TEXT': bytearr.decode('mac_roman'),
                               'STYLE': currentStyle})
            bytearr = bytearray()
            currentStyle = int.from_bytes(b, 'big') - 193
        elif b == b'\xff':
            nextByteIsLiteral = True
        elif b >= b'\x80' and b <= b'\xb0' and not nextByteIsLiteral:
            spaceOffsetPixels = int.from_bytes(b, 'big')
            spaces = int(spaceOffsetPixels / 10)
            for spaceIndex in range(spaces):
                bytearr += '&nbsp;'.encode('mac_roman')
        else:
            bytearr += b
            nextByteIsLiteral = False

    # Strings are padded
    if byteLen % 2 is not 0:
        f.read(1)

    if len(bytearr) > 0:
        output.append({'TEXT': bytearr.decode('mac_roman'),
                       'STYLE': currentStyle})

    # print('{} : {}'.format(bytearr, bytearr.decode('mac_roman')))
    return output


def readSimpleString(data):
    byteLen = int.from_bytes(data.read(2), 'big')
    s = bytearray()

    for i in range(0, byteLen):
        s += data.read(1)

    # Strings are padded
    if byteLen % 2 is not 0:
        data.read(1)

    return s.decode('mac_roman')


def readPage(articleNumber, inputFileName, data):
    global currentDestinationFolder

    titleOffset = 6
    data.seek(titleOffset)
    pageTitle = readComplexString(data)[0]['TEXT']

    zinename = os.path.basename(inputFileName)
    currentDestinationFolder = os.path.join(
        zinename, '{}-{}'.format(articleNumber, pageTitle))
    #print('folder {}'.format(folder))
    os.makedirs(currentDestinationFolder, exist_ok=True)

    #print('offset {}'.format(data.tell()))
    readStruct(data)

    print(pageTitle)


def extractPage(index, inputFile, pageOffset, pageEnd):
    #print('Page Offset {:02X}'.format(pageOffset))
    file = open(inputFile, 'rb')
    file.seek(pageOffset)

    data = file.read(pageEnd - pageOffset)

    file.close()

    readPage(index, inputFile, BytesIO(data))

    # sys.exit(0)


def extractFile(inputFile):
    pageDir = pagedirectory.PageDirectory()
    global compressionTokens
    compressionTokens = compressiontokens.CompressionTokens().get(inputFile)
    global imageProvider
    imageProvider = images.ImageProvider(inputFile)

    pages = pageDir.get(inputFile)
    for i in range(0, len(pages)):
        if i < len(pages) - 1:
            extractPage(i, inputFile, pages[i], pages[i+1])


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
