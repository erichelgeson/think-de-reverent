import sys
import os
import getopt
import shutil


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
