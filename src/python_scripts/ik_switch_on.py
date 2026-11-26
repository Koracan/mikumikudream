import mmdm_ik


def main():
    reading = mmdm_ik.switch(True)
    print('IK on at frame %d on the chain %s' % (reading['frame'], reading['chain']))


main()
