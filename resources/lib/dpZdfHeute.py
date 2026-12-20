# -*- coding: utf-8 -*-
"""
Data provider for ZDF heute

SPDX-License-Identifier: MIT
"""

# pylint: disable=too-many-lines,line-too-long
from ckfw.params import Params
from ckfw import utils as pyUtils
from .dpBase import DpBase


class DpZdfHeute(DpBase):
    """
    DpZdfHeute

    """

    URL_TV_PAGE = 'https://zdf-prod-futura.zdf.de/news/tv-page'

    def __init__(self, pAddon):
        super(DpZdfHeute, self).__init__(pAddon, 'DpZdfHeute')

    def loadData(self):
        """ Videos of the top list (stage of the tv page) """
        data = self._loadJson(self.URL_TV_PAGE)
        return self._mapEntries(pyUtils.extractJsonValue(data, 'stage', 'teaser'), self._teaserToModel)

    def loadBroadcasts(self, pUrl):
        """ Videos of all modules of a show page """
        resultArray = []
        data = self._loadJson(pUrl)
        modules = data.get('module') or []
        for module in modules:
            if isinstance(module, dict):
                resultArray.extend(self._mapEntries(module.get('teaser'), self._teaserToModel))
        return resultArray

    def _teaserToModel(self, teaser):
        """ Video entry from a teaser, None without video """
        dataModel = Params()
        dataModel.channel = 'ZDF'
        dataModel.id = teaser.get('id')
        dataModel.title = teaser.get('title')
        dataModel.description = teaser.get('description')
        dataModel.aired = self._extractDate(teaser)
        dataModel.image = self._extractImage(teaser)
        dataModel.url = self._extractVideo(teaser)
        if not dataModel.url:
            return None
        dataModel.mode = 'playZdfItem'
        if teaser.get('video') is not None:
            dataModel.duration = teaser.get('video').get('duration')
        return dataModel

    def loadShows(self):
        """ The shows (first module of the tv page) """
        data = self._loadJson(self.URL_TV_PAGE)
        return self._mapEntries(pyUtils.extractJsonValue(data, 'module', 0, 'teaser'), self._showToModel)

    def _showToModel(self, channel):
        """ Folder entry of a show, None without url """
        if not channel.get('url'):
            return None
        dataModel = Params()
        dataModel.channel = 'ZDF'
        dataModel.id = channel.get('id')
        dataModel.title = channel.get('title')
        dataModel.aired = self._extractDate(channel)
        dataModel.image = self._extractImage(channel)
        dataModel.url = channel.get('url')
        return dataModel

    ## https://zdf-prod-futura.zdf.de/news/abo-brands
    ## https://zdf-prod-futura.zdf.de/news/start-page

    def _loadMore(self):
                #
        data = self._loadJson('https://zdf-prod-futura.zdf.de/news/start-page')
        #
        data = data.get('navigation')
        data = data.get('menuItems')
        for menuItem in data:
            dataModel = Params()
            dataModel.channel = 'ZDF'
            dataModel.id = menuItem.get('id')
            dataModel.title = menuItem.get('title')
            dataModel.aired = self._extractDate(menuItem)
            dataModel.url = menuItem.get('url')

    def loadVideoUrl(self, pUrl):
        """
        Stream urls of a video (first quality of each format)

        Args:
            pUrl(str): stream api url of the teaser (streamApiUrlIOS, ...)

        Returns:
            dict: {'adaptive': [hls urls], 'mp4': [mp4 urls]}, empty lists if there is none

        Raises:
            Exception: network errors, no json
        """
        data = self._loadJson(pUrl, {'Api-Auth':'Bearer 20c238b5345eb428d01ae5c748c5076f033dfcc7'})
        #
        urls = {'application/x-mpegURL': [], 'video/mp4': []}
        for prio in pyUtils.extractJsonValue(data, 'priorityList') or []:
            for formitaeten in pyUtils.extractJsonValue(prio, 'formitaeten') or []:
                url = pyUtils.extractJsonValue(formitaeten, 'qualities', 0, 'audio', 'tracks', 0, 'uri')
                if url and formitaeten.get('mimeType') in urls:
                    urls[formitaeten.get('mimeType')].append(url)
        return {'adaptive': urls['application/x-mpegURL'], 'mp4': urls['video/mp4']}

    def _extractImage(self, rootElement):
        self.logger.debug('_extractImage from {}',rootElement)
        image = ''
        if rootElement.get('teaserImage') is not None:
            if rootElement.get('teaserImage').get('layouts') is not None:
                if rootElement.get('teaserImage').get('layouts').get('original') is not None:
                    image = rootElement.get('teaserImage').get('layouts').get('original')
                elif len(list(rootElement.get('teaserImage').get('layouts').keys())) > 0:
                    imageKey = list(rootElement.get('teaserImage').get('layouts').keys())[-1]
                    image = rootElement.get('teaserImage').get('layouts').get(imageKey)
        self.logger.debug('_extractImage found {}',image)
        return image

    def _extractVideo(self, rootElement):
        self.logger.debug('_extractVideo from {}',rootElement)
        videourl = ''
        if rootElement.get('video') is not None:
            if rootElement.get('video').get('streamApiUrlIOS') is not None:
                videourl = rootElement.get('video').get('streamApiUrlIOS')
            elif rootElement.get('video').get('streamApiUrlAndroid') is not None:
                videourl = rootElement.get('video').get('streamApiUrlAndroid')
            elif rootElement.get('video').get('streamApiUrlVoice') is not None:
                videourl = rootElement.get('video').get('streamApiUrlVoice')
        self.logger.debug('_extractVideo found {}',videourl)
        return videourl;

    def _extractDate(self, rootElement):
        """ editorialDate as local time 'YYYY-MM-DD HH:MM:SS', None without """
        value = rootElement.get('editorialDate')
        return value[0:19].replace('T', ' ') if value else None
