# Parse correctly using Resource fork
import sys
import os
import getopt

import pagedirectory


def extractPage(inputFile, pageOffset):
    print('Page Offset {:02X}'.format(pageOffset))

def extractFile(inputFile):
    pageDir = pagedirectory.PageDirectory()
    pages = pageDir.get(inputFile)
    for pageOffset in pages:
        extractPage(inputFile, pageOffset)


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
