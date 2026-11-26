import mmdm_ik


def main():
    reading = mmdm_ik.clear()
    print('no IK switch record at frame %d on the chain %s' % (reading['frame'], reading['chain']))


main()
