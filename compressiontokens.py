import rez


class CompressionTokens:

    def get(self, fileName):
        tokens = []

        compressionTokenResources = rez.get(fileName, 'CpTk')
        for res in compressionTokenResources:
            filelength = len(res.data)

            offset = 2
            while (offset < filelength):
                bytearr = bytearray()
                byteLen = res.data[offset]

                for i in range(0, byteLen):
                    bytearr += res.data[offset + i + 1].to_bytes(1, 'big')

                tokens.append(bytearr.decode('mac_roman'))
                offset += 32

        return tokens
