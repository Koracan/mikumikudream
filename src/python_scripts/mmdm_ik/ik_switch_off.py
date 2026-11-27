from mmdm_ik import switch


def main():
    reading = switch.switch(False)
    print('IK off at frame %d on the chain %s' % (reading['frame'], reading['chain']))


main()
