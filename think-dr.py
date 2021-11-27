# Parse correctly using Resource fork
import sys
import os
import getopt

import pagedirectory
import packbits


def extractPage(inputFile, pageOffset, pageEnd):
    print('Page Offset {:02X}'.format(pageOffset))
    file = open(inputFile, 'rb')
    file.seek(pageOffset)
    data = file.read(pageEnd - pageOffset)
    # print(packbits.decode(data))
    print(data)
    file.close()
    sys.exit(0)


def extractFile(inputFile):
    pageDir = pagedirectory.PageDirectory()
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
