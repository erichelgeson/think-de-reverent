import sys
import os
import getopt
from bitstring import ConstBitStream
import shutil
import bisect

compressionTokens = []


def usage():
    print("think-d-reverent.py -i <inputfile> -o <outputfile>")


def extractMacString(f):
    start = f.tell()

    byteLen = int.from_bytes(f.read(1), 'big')

    if byteLen == 0:
        return

    bytesRead = 0
    bytearr = bytearray()
    while True:
        b = f.read(1)
        bytesRead += 1
        if bytesRead > byteLen:
            raise Exception(
                'Incorrect string length expected {} got {} at file location {:02X}'.format(byteLen, bytesRead, f.tell()))

        if b == b'\x00':
            tokenId = int.from_bytes(f.read(1), 'big')
            bytesRead += 1

            print('{} {}'.format(bytearr, tokenId))

            if tokenId < len(compressionTokens):
                tokenString = compressionTokens[tokenId]
                # FC precursor indicates to capitalise the token
                if len(bytearr) > 0 and bytearr[-1:] == b'\xfc':
                    tokenString = tokenString.capitalize()
                    bytearr.pop()
                # FB precusors indicates to capitalise and append a space to the token
                elif len(bytearr) > 0 and bytearr[-1:] == b'\xfb':
                    tokenString = tokenString.capitalize() + ' '
                    bytearr.pop()

                token = bytes(tokenString, 'mac_roman')
                bytearr += token
            else:
                print('Couldnt interpret string value {}'.format(tokenId))
        else:
            bytearr += b

        if bytesRead == byteLen:
            break

    # if bytesRead < byteLen:
    #    bytesunknown = f.read(byteLen - bytesRead)
    #    with open('missingstrings.txt', 'a') as f2:
    #        f2.write('{} - {}\n'.format(bytes, bytesunknown))

    # f.read(1)

    print('{} : {}'.format(bytearr, bytearr.decode('mac_roman')))
    return bytearr.decode('mac_roman')


def extractArticle(f, articleNumber, start, end, image_byte_offsets):
    f.seek(start)

    # Advance by 8 bytes to skip title marker and options
    header_options = f.read(7)
    title = extractMacString(f)

    zinename = os.path.basename(f.name)
    folder = os.path.join(zinename, '{}-{}'.format(articleNumber, title))
    #print('folder {}'.format(folder))
    os.makedirs(folder, exist_ok=True)

    while f.tell() < end:
        str = extractMacString(f)
        with open(os.path.join(folder, 'text.txt'), 'a') as f3:
            f3.write('{}\n'.format(str))

    for image_byte_offset in image_byte_offsets:
        f.seek(image_byte_offset)
        f.read(5)  # read past the header
        imageResourceIndex = int.from_bytes(f.read(1), 'big')
        os.system('deark {}'.format(os.path.join(
            'PICT', 'PICT.{}'.format(imageResourceIndex))))
        numberOfStrips = len([name for name in os.listdir('.') if os.path.isfile(
            name) and name.startswith('output.')])
        if numberOfStrips > 1:
            os.system('convert -append *.png {}.png'.format(imageResourceIndex))
        else:
            os.system('mv output.000.png {}.png'.format(imageResourceIndex))

        command = 'mv {} "{}"'.format(
            '{}.png'.format(imageResourceIndex), folder)
        # print(command)
        os.system(command)

        os.system('rm *.png')


def extractFile(fileName):
    os.system('rm missingstrings.txt')
    f = open(fileName, "rb")

    bitStream = ConstBitStream(filename=fileName)

    # Check for magic file marker
    found = bitStream.find('0x4e474d43', bytealigned=True)
    if not found:
        raise Exception('Not a THINK reference File!')
    print('This is a THINK reference file')

    os.makedirs('PICT', exist_ok=True)
    os.system('rfx cp "{}".rdump//PICT PICT'.format(fileName))

    os.makedirs('CompressTokens', exist_ok=True)
    os.system('rfx cp "{}".rdump//CpTk CompressTokens'.format(fileName))
    global compressionTokens
    compressionTokens = readCompressionTokens(
        os.path.join('CompressTokens', 'CpTk.128'))
    for i in range(0, len(compressionTokens)):
        print('{} : {}'.format(i, compressionTokens[i]))

    all_heading_start_bytes = [i >> 3 for i in list(
        bitStream.findall('0x445200', bytealigned=True))]

    all_image_start_bytes = [i >> 3 for i in list(
        bitStream.findall('0x0006C3F000', bytealigned=True))]

    for i in range(0, len(all_heading_start_bytes)):
        heading_byte_offset = all_heading_start_bytes[i]
        end_offset = None
        if i < len(all_heading_start_bytes) - 1:
            end_offset = all_heading_start_bytes[i + 1]

        image_byte_offsets = []

        if end_offset is not None:
            lower_bound_index = bisect.bisect_left(
                all_image_start_bytes, heading_byte_offset)
            upper_bound_index = bisect.bisect_right(
                all_image_start_bytes, end_offset, lo=lower_bound_index)
            image_byte_offsets = all_image_start_bytes[lower_bound_index:upper_bound_index]

        # TODO - case when None

        extractArticle(f, i + 1, heading_byte_offset,
                       end_offset, image_byte_offsets)

       # print('Heading index {:02X}, Options {}, Title : {}'.format(
       #     heading_byte_offset, header_options, headingText))
    try:
        shutil.rmtree('PICT')
        # shutil.rmtree('CompressTokens')
    except:
        print()


def readCompressionTokens(filename):
    filelength = os.stat(filename).st_size

    cpf = open(filename, "rb")

    tokens = []
    offset = 2
    while (offset < filelength):
        cpf.seek(offset)
        tokens.append(extractMacString(cpf))
        offset += 32

    cpf.close()
    return tokens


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
