# Parse correctly using Resource fork
import sys
import os
import getopt

import pagedirectory
import compressiontokens
import images
import xdef
import finf
import packbits

import domonic
from curses import wrapper


from io import BytesIO

compressionTokens = []
imageProvider = ''
currentDestinationFolder = ''
fontMapper = ''

site = ''
inputFile = None


def printLog(s):
    with open('log.txt', 'a') as f2:
        f2.write('{}\n'.format(s))


def printError(s):
    with open('error.txt', 'a') as f2:
        f2.write('{}\n'.format(s))


def printStyle(s):
    with open('styles.txt', 'a') as f2:
        f2.write('{}\n'.format(s))


styleMap = {
    0: ['bold'],
    1: [],
    2: [],
    3: ['bold'],
    4: ['bold', 'h1'],
    5: [],
    6: ['italic'],
    7: ['monospace'],
    8: [],
    9: [],
    10: [],
    11: [],
    12: [],
    13: [],
    14: [],
    15: []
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
    global fontMapper
    text = site.createTextNode(asset['TEXT'])
    styleIndex = asset['STYLE']

    span = site.createElement('span')
    span.append(text)
    #print('Style Index : {} Style Count : {}'.format(styleIndex, len(fontInfo)))

    style = fontMapper.get(styleIndex + 1)

    span.style.fontSize = style['SIZE']

    if 'BOLD' in style:
        span.style.fontWeight = 'bold'

    if 'ITALIC' in style:
        span.style.fontStyle = 'italic'

    if 'FONT' in style:
        span.style.fontFamily = style['FONT']

    return span
    # if isHeading1(style):
    #    div = site.createElement('div')
    #    div.append(text)
    #    div.style.fontSize = '16px'
    #    return div

    if isBold(style):
        b = site.createElement('b')
        b.append(text)
        return b

    if isItalic(style):
        i = site.createElement('i')
        i.append(text)
        return i

    if isMonospace(style):
        span = site.createElement('span')
        span.append(text)
        span.style.fontFamily = 'courier'
        return span

    return text


def getImageElementFromAsset(lastYCoord, xcoord, ycoord, asset):
    imageIndex = asset['IMAGE']
    width = asset['WIDTH']
    xOffsetInCharacters = asset['XOFFSETCHARS']

    global site
    global imageProvider
    global currentDestinationFolder

    im = imageProvider.generateAndReturnPath(
        currentDestinationFolder, imageIndex)

    if im is None:
        div = site.createElement('div')
        div.append(site.createTextNode('Missing image Resource!'))
        return div

    imageNode = domonic.img(_src=im['path'], _width='{}'.format(width))

    y = ycoord - im['height']

    # Nasty Hacks
    if y < 0:
        y = 0
    if y < lastYCoord + 11:
        y = lastYCoord + 11

    div = site.createElement('div')
    div.style.position = 'absolute'
    div.style.left = '{}px'.format(xcoord + (9 * xOffsetInCharacters))
    div.style.top = '{}px'.format(y)
    div.append(imageNode)

    return div


def generateIndexFile(inputFile):
    global pages
    global site

    pages = xdef.XDef().get(inputFile)

    site = domonic.html()

    # l1 = domonic.link(_href="https://fonts.googleapis.com", _rel="preconnect")
    # l2 = domonic.link(_href="https://fonts.gstatic.com",
    # _rel = "preconnect", __crossorigin = "anonymous")
    # l3 = domonic.link(_href="https://fonts.googleapis.com/css2?family=Barlow&display=swap",
    # _rel="stylesheet")

    # site.append(l1)
    # site.append(l2)
    # site.append(l3)

    ul = domonic.ul()
    # ul.style.fontFamily = "'Barlow', sans-serif"
    ul.style.fontFamily = "'Arial'"

    for pageIndex in range(0, len(pages)):
        li = domonic.li()
        path = '{}/index.html'.format(pageIndex)
        title = pages[pageIndex]
        container = domonic.a(_href=path)
        text = site.createTextNode(title)
        container.append(text)
        li.append(container)
        ul.append(li)

    site.append(ul)

    os.makedirs(os.path.basename(inputFile), exist_ok=True)
    with open(os.path.join(os.path.basename(inputFile), 'index.html'), 'w') as f2:
        f2.write(site.toString())


def readStruct(articleNumber, data):
    printLog('reading struct at offset {}'.format(data.tell()))

    global site
    global currentDestinationFolder
    site = domonic.html()
    l1 = domonic.link(_href="https://fonts.googleapis.com", _rel="preconnect")
    l2 = domonic.link(_href="https://fonts.gstatic.com",
                      _rel="preconnect", __crossorigin="anonymous")
    l3 = domonic.link(_href="https://fonts.googleapis.com/css2?family=Barlow&display=swap",
                      _rel="stylesheet")
    # site.append(l1)
    # site.append(l2)
    # site.append(l3)

    lastYCoord = 0

    stringCount = int.from_bytes(data.read(2), 'big')

    while stringCount == 0:
        stringCount = int.from_bytes(data.read(2), 'big')

    if stringCount > 254 or stringCount == 0:
        stringCount = int.from_bytes(data.read(2), 'big')
    # else:
    #    unknown2 = int.from_bytes(data.read(2), 'big')

    printLog('Reading Struct with {} strings in it'.format(stringCount))

    container = site.createElement('div')
    container.style.backgroundColor = 'white'
    container.style.width = '490px'
    container.style.margin = 'auto'
    container.style.position = 'relative'

    site.append(container)
    site.style.backgroundColor = '#777777'

    stylesUsed = []

    lastStyle = None
    for i in range(0, stringCount):
        #print('reading string {}'.format(i))
        unknown2 = int.from_bytes(data.read(2), 'big')
        printLog('String {} unknown value {}'.format(i, unknown2))

        ycoord = int.from_bytes(data.read(2), 'big')
        xcoord = int.from_bytes(data.read(2), 'big')
        assets = readComplexString(data, lastStyle)

        for asset in assets:
            if 'TEXT' in asset:
                style = asset['STYLE']

                if not style in stylesUsed:
                    stylesUsed.append(style)

                paragraph = site.createElement('div')
                # paragraph.style.paddingLeft = '{}px'.format(xcoord)
                #paragraph.style.fontFamily = "'Barlow', sans-serif"
                paragraph.style.fontFamily = "'Arial', sans-serif"
                paragraph.style.fontSize = '9pt'
                paragraph.style.position = 'absolute'
                paragraph.style.padding = '0'
                paragraph.style.margin = '0'
                paragraph.style.left = '{}px'.format(xcoord)
                paragraph.style.top = '{}px'.format(ycoord)
                paragraph.append(getTextElementFromAsset(asset))
                container.append(paragraph)

                lastStyle = style
            if 'IMAGE' in asset:
                container.append(getImageElementFromAsset(
                    lastYCoord, xcoord, ycoord, asset))

        #print('{} : {} : {}'.format(xcoord, ycoord, asset))

        lastYCoord = ycoord

    container.style.height = '{}px'.format(lastYCoord)

    with open(os.path.join(currentDestinationFolder, 'index.html'), 'w') as f2:
        f2.write(site.toString())

    printStyle('Article {} Styles Used {}'.format(articleNumber, stylesUsed))


def readComplexString(fin, lastStyle):
    #print('Reading complex string at offset 0x{:02X}'.format(fin.tell()))

    hadImage = False

    output = []

    global compressionTokens

    byteLen = int.from_bytes(fin.read(2), 'big')

    if byteLen == 0:
        return ''

    buffer = fin.read(byteLen)

    f = BytesIO(buffer)

    xOffsetInCharacters = 0

    bytearr = bytearray()

    bytesRead = 0
    currentStyle = 0

    if lastStyle is not None:
        currentStyle = lastStyle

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

            #print('{} {}'.format(bytearr, tokenId))

            if nextTokenModifier == b'\xf0':  # Image
                # Store whatever we have so far as a string
                if len(bytearr) > 0:
                    output.append({'TEXT': bytearr.decode('mac_roman'),
                                   'STYLE': currentStyle})
                    bytearr = bytearray()

                width = int.from_bytes(f.read(2), 'big')
                bytesRead += 2
                output.append({'IMAGE': tokenId, 'WIDTH': width,
                              'XOFFSETCHARS': xOffsetInCharacters})
                hadImage = True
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
                printError('Couldnt interpret string value {}'.format(tokenId))
            # Reset the token modifier
            nextTokenModifier = None
        elif b >= b'\xc1' and b <= b'\xcf':
            if len(bytearr) > 0:
                output.append({'TEXT': bytearr.decode('mac_roman'),
                               'STYLE': currentStyle})
            bytearr = bytearray()
            currentStyle = int.from_bytes(b, 'big') - 193
        elif b == b'\xff':
            nextByteIsLiteral = True
        elif b >= b'\x80' and b <= b'\xd8' and not nextByteIsLiteral:
            spaceOffsetPixels = int.from_bytes(b, 'big')
            spaces = int(spaceOffsetPixels / 10)
            xOffsetInCharacters += spaces
            for spaceIndex in range(spaces):
                bytearr += '&nbsp;'.encode('mac_roman')
        else:
            bytearr += b
            xOffsetInCharacters += 1
            nextByteIsLiteral = False

    # Strings are padded
    if byteLen % 2 is not 0:
        fin.read(1)

    if len(bytearr) > 0:
        output.append({'TEXT': bytearr.decode('mac_roman'),
                       'STYLE': currentStyle})

    if hadImage:
        with open("images.txt", "a") as file:
            file.write('Image found in {}\n'.format(buffer.hex()))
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
    pageTitle = readComplexString(data, None)[0]['TEXT']

    zinename = os.path.basename(inputFileName)
    currentDestinationFolder = os.path.join(
        zinename, '{}'.format(articleNumber))
    # print('folder {}'.format(folder))
    os.makedirs(currentDestinationFolder, exist_ok=True)

    # print('offset {}'.format(data.tell()))
    readStruct(articleNumber, data)

    printLog('Finished reading article {} titled {} at offset {}'.format(
        articleNumber, pageTitle, data.tell()))


def extractPage(index, inputFile, pageOffset, pageEnd):
    # print('Page Offset {:02X}'.format(pageOffset))
    file = open(inputFile, 'rb')
    file.seek(pageOffset)

    data = file.read(pageEnd - pageOffset)

    file.close()

    readPage(index, inputFile, BytesIO(data))

    printLog('Page contains {} bytes'.format(len(data)))
    # sys.exit(0)


def extractFile(stdscr):
    stdscr.clear()

    global inputFile

    stdscr.addstr(1, 1, 'Generating index file...')
    generateIndexFile(inputFile)

    stdscr.refresh()
    pageDir = pagedirectory.PageDirectory()
    global compressionTokens
    compressionTokens = compressiontokens.CompressionTokens().get(inputFile)
    global imageProvider
    imageProvider = images.ImageProvider(inputFile)
    global fontMapper
    fontMapper = finf.FontMapper(inputFile)

    pages = pageDir.get(inputFile)

    finalPageOffset = pages[len(pages) - 1]
    fileSize = os.stat(inputFile).st_size

    # When the final PgDr marker is the file size (like with Develop articles) the index page appears to be first in the file, otherwise its the last page
    indexPageIndex = len(pages) - 1
    if finalPageOffset == fileSize:
        indexPageIndex = 0

    for i in range(0, len(pages)):
        pageStart = pages[i]

        pageEnd = os.stat(inputFile).st_size

        if i < len(pages) - 1:
            pageEnd = pages[i + 1]

        try:
            stdscr.addstr(
                3, 1, 'Extracting page {} of {}...'.format(i, len(pages)))
            stdscr.refresh()

            extractPage(i, inputFile, pageStart, pageEnd)
        except:
            printError('Catastrophic Failure to parse page {}'.format(i))


def usage():
    print("think-dr.py -i <inputfile> -o <outputfile>")


def main(argv):
    global inputFile
    print("Think De Reverent")
    print("=================")

    try:
        opts, args = getopt.getopt(argv, "hi:o", ["ifile=", "ofile="])
    except getopt.GetoptError:
        usage()
        sys.exit(2)

    inputFile = None

    for opt, arg in opts:
        if opt == '-h':
            usage()
            sys.exit()
        elif opt in ("-i", "--ifile"):
            inputFile = arg
        elif opt in ("-o", "--ofile"):
            outputfile = arg

    if inputFile is None:
        print("Input file must be specified")
        sys.exit(2)

    print("Input file : {}".format(inputFile))

    os.system('rm log.txt')
    os.system('rm styles.txt')

    wrapper(extractFile)


if __name__ == "__main__":
    main(sys.argv[1:])
