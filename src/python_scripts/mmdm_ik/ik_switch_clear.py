from mmdm_ik import switch


def main():
    reading = switch.clear()
    print('no IK switch record at frame %d on the chain %s' % (reading['frame'], reading['chain']))


main()
