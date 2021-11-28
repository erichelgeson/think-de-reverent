import sys
import os
import getopt
import shutil

import macresources


def getIndividual(fileName, rType, index):
    resType = bytes(rType, 'mac_roman')
    with open('{}.rdump'.format(fileName), 'rb') as f:
        raw = f.read()
        cached_resources = list(macresources.parse_rez_code(raw))
        resources = [foundres for foundres in cached_resources if foundres.type ==
                     resType and foundres.id == index]
        if len(resources) == 0:
            return None

        return resources[0]


def get(fileName, rType):
    resType = bytes(rType, 'mac_roman')
    with open('{}.rdump'.format(fileName), 'rb') as f:
        raw = f.read()
        cached_resources = list(macresources.parse_rez_code(raw))
        resources = [
            foundres for foundres in cached_resources if foundres.type == resType]
        return resources


def dumpResource(resourceFilename, resourceType):
    os.makedirs(resourceType, exist_ok=True)
    os.system(
        'rfx cp "{}".rdump//{} {}'.format(resourceFilename, resourceType, resourceType))


def clearResource(resourceType):
    if len(resourceType) is not 4:
        return
    try:
        os.system('rm -r {}'.format(resourceType))
        shutil.rmtree(resourceType)
    except:
        print()
