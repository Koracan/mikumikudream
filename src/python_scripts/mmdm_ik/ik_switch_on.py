from mmdm_ik import switch


def main():
    reading = switch.switch(True)
    print('IK on at frame %d on the chain %s' % (reading['frame'], reading['chain']))


main()
