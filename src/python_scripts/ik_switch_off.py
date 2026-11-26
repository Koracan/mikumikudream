import mmdm_ik


def main():
    reading = mmdm_ik.switch(False)
    print('IK off at frame %d on the chain %s' % (reading['frame'], reading['chain']))


main()
