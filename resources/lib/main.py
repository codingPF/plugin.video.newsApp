# -*- coding: utf-8 -*-
"""
The main addon module

SPDX-License-Identifier: MIT

"""
import datetime
from ckfw.kodi import Kodi
from ckfw.kodiUi import KodiUI
from ckfw import utils as pyUtils
from .dpTagesschau import DpTagesschau
from .dpZdfHeute import DpZdfHeute
#
class Main(Kodi):
    """
    The plugin: top list (ARD and ZDF), ARD folder with archive days, ZDF shows, playing
    """

    # setting ARDArchiveDays: allowed range and value if invalid
    ARCHIVE_DAYS_MIN = 1
    ARCHIVE_DAYS_MAX = 14
    ARCHIVE_DAYS_DEFAULT = 3
    # localized texts (strings.po)
    TEXT_NO_VIDEO = 30020
    TEXT_ARCHIVE = 30021

    def __init__(self):
        """ Plugin call with the parameters of sys.argv """
        super(Main, self).__init__()
        self.logger = self.createLogger('MAIN')
        #

    def run(self):
        """ Handles one plugin call (parameter mode; missing or unknown: top list) """
        mode = self.getParameters('mode')
        self.logger.info('Run Plugin with Parameters {}', self.getParameters())
        if mode == 'playZdfItem':
            self._playZdf(self._urlParameter())
        elif mode == self.DOWNLOAD_MODE:
            self.runDownload()
        elif mode == 'downloadZdfItem':
            self._downloadZdf(self.getParameters('targetUrl'))
        elif mode == 'play':
            self._play(self._urlParameter())
        elif mode == 'zdfFolder':
            self._generateZdfFolder()
        elif mode == 'zdfEntity':
            self._generateZdfEntity(self._urlParameter())
        elif mode == 'ardFolder':
            self._generateArdFolder()
        elif mode == 'ARDArchive':
            self._generateARDArchive(self.getParameters('date'))
        else:
            self._generateTopNewsList()

    def _urlParameter(self):
        """ The url of the call (parameter urlB64), '' without """
        value = self.getParameters('urlB64')
        return pyUtils.b64decode(value) if value else ''

    # General
    def isUseZdf(self):
        """ Setting: show ZDF """
        return self.getSetting('useZDF') == 'true'

    def isUseArd(self):
        """ Setting: show ARD """
        return self.getSetting('useARD') == 'true'

    def getARDArchiveDaysBack(self):
        """ Setting: days of the ARD archive (ARCHIVE_DAYS_MIN..MAX, ARCHIVE_DAYS_DEFAULT if invalid) """
        days = pyUtils.int_or_none(self.getSetting('ARDArchiveDays'))
        if days is None:
            return self.ARCHIVE_DAYS_DEFAULT
        return max(self.ARCHIVE_DAYS_MIN, min(self.ARCHIVE_DAYS_MAX, days))

    # Play

    def _play(self, pUrl):
        """ Resolves the call to pUrl; without url the call fails """
        if not pUrl:
            self.logger.error('play failed: no url')
            self.playFailed(self.TEXT_NO_VIDEO)
            return
        self.logger.info('Play Url {}', pUrl)
        self.playItem(pUrl)

    def _zdfLinks(self, pUrl):
        """ Stream urls of a ZDF video (DpZdfHeute.loadVideoUrl), {} on an error (logged) """
        self.logger.debug('resolve target url for ZDF {}', pUrl)
        try:
            vLinks = DpZdfHeute(self).loadVideoUrl(pUrl)
        except Exception as err:  # pylint: disable=broad-except
            self.logger.error('ZDF video not loaded {}: {!r}', pUrl, err)
            vLinks = {}
        self.logger.debug('VideoUrls {}', vLinks)
        return vLinks

    def _downloadZdf(self, pUrl):
        """ Downloads the first mp4 of a ZDF video (context menu) """
        urls = self._zdfLinks(pUrl).get('mp4', []) if pUrl else []
        if not urls:
            self.logger.error('download failed: no mp4 for {}', pUrl)
            self.showNotification(self.TEXT_NO_VIDEO)
            return
        self.runDownload(urls[0])

    def _playZdf(self, pUrl):
        """ Resolves a ZDF video: first adaptive (hls) stream, else first mp4 """
        vLinks = self._zdfLinks(pUrl)
        urls = vLinks.get('adaptive', []) + vLinks.get('mp4', [])
        if not urls:
            self.logger.error('play failed: no stream for {}', pUrl)
            self.playFailed(self.TEXT_NO_VIDEO)
            return
        self._play(urls[0])

    # Processors

    def _generateArdFolder(self):
        """ ARD folder: one archive folder per day (setting ARDArchiveDays), then the videos of the news """
        self.logger.debug('_generateArdFolder')
        dataArray = DpTagesschau(self).loadShows()
        ui = KodiUI(self)
        archiveIcon = self.getIconPath('ard.png')
        today = datetime.date.today()
        for i in range(self.getARDArchiveDaysBack()):
            day = today - datetime.timedelta(days=i)
            # ISO date in every language (user 21.12.2026)
            title = self.localizeString(self.TEXT_ARCHIVE).format(day.isoformat())
            ui.addDirectoryItem(pTitle=title, pUrl=self.generateUrl({'mode': 'ARDArchive', 'date': day.isoformat()}),
                                pIcon=archiveIcon)
        ui.addItems(dataArray, 'play')
        ui.render()

    def _generateZdfEntity(self, pUrl):
        """ Videos of a ZDF show """
        self.logger.debug('_generateZdfEntity')
        self._renderItems(DpZdfHeute(self).loadBroadcasts(pUrl), 'playZdfItem')

    def _generateZdfFolder(self):
        """ ZDF folder: the shows """
        self.logger.debug('_generateZdfFolder')
        ui = KodiUI(self)
        ui.addDirectories(DpZdfHeute(self).loadShows(), 'zdfEntity')
        ui.render()
        self.setViewId(self.resolveViewId('THUMBNAIL'))

    def _generateARDArchive(self, pDate):
        """ Broadcasts of one day of the ARD archive; an invalid day gives an empty list """
        self.logger.debug('_generateARDArchive {}', pDate)
        if pyUtils.date_from_iso(pDate) is not None:
            entries = DpTagesschau(self).loadArchive(pDate)
        else:
            self.logger.error('invalid archive date {}', pDate)
            entries = []
        self._renderItems(entries, 'play')

    def _renderItems(self, pEntries, pMode):
        """
        Shows a list of videos

        Args:
            pEntries(list): Params of the data providers

            pMode(str): mode of the plugin call that plays an entry
        """
        ui = KodiUI(self)
        ui.addItems(pEntries, pMode)
        ui.render()

    def _loadSource(self, pName, pLoader):
        """
        Entries of one source for the top list; on an error the other source is still shown.

        Args:
            pName(str): name of the source for the log

            pLoader(function): returns the entries

        Returns:
            list: the entries, [] on an error (logged)
        """
        try:
            return pLoader()
        except Exception as err:  # pylint: disable=broad-except
            self.logger.error('{} not loaded: {!r}', pName, err)
            return []

    def _generateTopNewsList(self):
        """
        Top list: folders for ARD and ZDF plus the current videos of both,
        newest first, videos without air date (livestream) at the end
        """
        self.logger.debug('_generateTopNewsList')
        dataArray = []
        ui = KodiUI(self)
        #
        if self.isUseArd():
            dataArray.extend(self._loadSource('ARD', DpTagesschau(self).loadData))
            ui.addDirectoryItem(pTitle='ARD', pUrl=self.generateUrl({'mode': 'ardFolder'}), pIcon=self.getIconPath('ard.png'))
        #
        if self.isUseZdf():
            dataArray.extend(self._loadSource('ZDF', DpZdfHeute(self).loadData))
            ui.addDirectoryItem(pTitle='ZDF', pUrl=self.generateUrl({'mode': 'zdfFolder'}), pIcon=self.getIconPath('zdf.png'))
        #
        dataArray = sorted(dataArray, key=lambda d: d.aired or '', reverse=True)
        #
        ui.addItems(dataArray)
        ui.render()
