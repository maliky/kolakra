# -*- coding: utf-8 -*-
"""Cancel and close all open order on testnet."""

import sys
from Tests.utils import Test
import logger
from kolaKraBot.multi_kola import MarketAuditeur


def main_prg():
    """Main program."""
    logger.getLogger("").setLevel("DEBUG")
    logger.info("Creating server")
    tma = MarketAuditeur(live=False)
    logger.info("Starting server")
    tma.start_server()
    logger.info("Running object Test server")

    T = Test(tma)
    logger.info(T.close_and_cancel())
    tma.stop_server()
    sys.exit()


if __name__ == "__main__":
    main_prg()
