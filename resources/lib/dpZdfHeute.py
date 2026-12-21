# -*- coding: utf-8 -*-
"""
Data provider for ZDF heute

SPDX-License-Identifier: MIT
"""

# pylint: disable=line-too-long
from ckfw import utils as pyUtils
from .dpBase import DpBase


class DpZdfHeute(DpBase):
    """
    Videos of the ZDF heute app: stage (top list), shows (ZDF folder), videos of a show and their streams
    """

    CHANNEL = 'ZDF'
    URL_TV_PAGE = 'https://zdf-prod-futura.zdf.de/news/tv-page'
    VIDEO_API_HEADER = {'Api-Auth': 'Bearer 20c238b5345eb428d01ae5c748c5076f033dfcc7'}
    IMAGE_LAYOUT = 'original'
    # stream api urls of a teaser video, in this order
    VIDEO_KEYS = ('streamApiUrlIOS', 'streamApiUrlAndroid', 'streamApiUrlVoice')

    def __init__(self, pAddon):
        """
        Args:
            pAddon(Kodi): the addon
        """
        super(DpZdfHeute, self).__init__(pAddon, 'DpZdfHeute')

    def loadData(self):
        """
        Videos of the top list (stage of the tv page)

        Returns:
            list: Params, entries without video are skipped

        Raises:
            Exception: network errors, no json
        """
        data = self.loader.loadJson(self.URL_TV_PAGE)
        return self._mapEntries(pyUtils.extractJsonValue(data, 'stage', 'teaser'), self._teaserToModel)

    def loadBroadcasts(self, pUrl):
        """
        Videos of all modules of a show page

        Args:
            pUrl(str): url of the show page

        Returns:
            list: Params, entries without video are skipped

        Raises:
            Exception: network errors, no json
        """
        resultArray = []
        data = self.loader.loadJson(pUrl)
        for module in data.get('module') or []:
            if isinstance(module, dict):
                resultArray.extend(self._mapEntries(module.get('teaser'), self._teaserToModel))
        return resultArray

    def _teaserToModel(self, pTeaser):
        """ Video entry from a teaser, None without video """
        url = self._extractVideo(pTeaser)
        if not url:
            return None
        dataModel = self._newModel(pTeaser.get('id'), pTeaser.get('title'), self._extractDate(pTeaser),
                                   self._extractImage(pTeaser), url)
        dataModel.description = pTeaser.get('description')
        dataModel.mode = 'playZdfItem'
        # the mp4 is resolved by the download call (like playZdfItem)
        dataModel.downloadUrl = url
        dataModel.downloadMode = 'downloadZdfItem'
        dataModel.duration = pyUtils.extractJsonValue(pTeaser, 'video', 'duration')
        return dataModel

    def loadShows(self):
        """
        The shows (first module of the tv page)

        Returns:
            list: Params with the url of the show page, entries without url are skipped

        Raises:
            Exception: network errors, no json
        """
        data = self.loader.loadJson(self.URL_TV_PAGE)
        return self._mapEntries(pyUtils.extractJsonValue(data, 'module', 0, 'teaser'), self._showToModel)

    def _showToModel(self, pShow):
        """ Folder entry of a show, None without url """
        if not pShow.get('url'):
            return None
        return self._newModel(pShow.get('id'), pShow.get('title'), self._extractDate(pShow),
                              self._extractImage(pShow), pShow.get('url'))

    def loadVideoUrl(self, pUrl):
        """
        Stream urls of a video (first quality of each format), never from the cache

        Args:
            pUrl(str): stream api url of the teaser (streamApiUrlIOS, ...)

        Returns:
            dict: {'adaptive': [hls urls], 'mp4': [mp4 urls]}, empty lists if there is none

        Raises:
            Exception: network errors, no json
        """
        data = self.loader.loadJson(pUrl, self.VIDEO_API_HEADER, pAge=0, pStore=False)
        #
        urls = {'application/x-mpegURL': [], 'video/mp4': []}
        for prio in pyUtils.extractJsonValue(data, 'priorityList') or []:
            for formitaeten in pyUtils.extractJsonValue(prio, 'formitaeten') or []:
                url = pyUtils.extractJsonValue(formitaeten, 'qualities', 0, 'audio', 'tracks', 0, 'uri')
                if url and formitaeten.get('mimeType') in urls:
                    urls[formitaeten.get('mimeType')].append(url)
        return {'adaptive': urls['application/x-mpegURL'], 'mp4': urls['video/mp4']}

    def _extractImage(self, pElement):
        """ Image url (layout IMAGE_LAYOUT, else the last one), '' without """
        return self._pickImage(pyUtils.extractJsonValue(pElement, 'teaserImage', 'layouts'), self.IMAGE_LAYOUT)

    def _extractVideo(self, pElement):
        """ Stream api url of the teaser video (first of VIDEO_KEYS), '' without """
        for key in self.VIDEO_KEYS:
            url = pyUtils.extractJsonValue(pElement, 'video', key)
            if url is not None:
                return url
        return ''

    def _extractDate(self, pElement):
        """ editorialDate as local time 'YYYY-MM-DD HH:MM:SS', None without """
        return self._localTime(pElement.get('editorialDate'))
