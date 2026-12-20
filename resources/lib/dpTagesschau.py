# -*- coding: utf-8 -*-
"""
Data provider for Tagesschau

SPDX-License-Identifier: MIT
"""

# pylint: disable=too-many-lines,line-too-long
import json
import re
import datetime
from ckfw.params import Params
from ckfw import utils as pyUtils
from .dpBase import DpBase

try:
    from html import unescape  # Python 3
except ImportError:  # Python 2
    from HTMLParser import HTMLParser
    unescape = HTMLParser().unescape


class DpTagesschau(DpBase):
    """
    DpTagesschau

    """

    URL_CHANNELS = 'https://www.tagesschau.de/api2u/channels'
    URL_NEWS = 'https://www.tagesschau.de/api2u/news'
    URL_ARCHIVE = 'https://www.tagesschau.de/archiv/sendungen?datum={}'
    # json of the archive page in data-v attributes; [^"]* stays inside the attribute
    ARCHIVE_DATA = re.compile(r'data-v\s*=\s*"([^"]*)"')
    # broadcastedOnDateTime, e.g. 2026-12-19T19:00:00+0000
    ARCHIVE_TIME = '%Y-%m-%dT%H:%M:%S%z'

    def __init__(self, pAddon):
        super(DpTagesschau, self).__init__(pAddon, 'DpTagesschau')

    def loadData(self):
        #
        self.logger.debug('loadData')
        data = self._loadJson(self.URL_CHANNELS)
        return self._mapEntries(data.get('channels'), self._channelToModel)

    def _channelToModel(self, channel):
        """ Entry of the top list from a channel, None without video """
        dataModel = Params()
        dataModel.channel = 'ARD'
        dataModel.id = channel.get('sophoraId')
        dataModel.title = channel.get('title')
        dataModel.aired = self._extractDate(channel)
        dataModel.image = self._extractImage(channel)
        dataModel.url = self._extractVideo(channel)
        if not dataModel.url:
            return None
        dataModel.duration = self._extractDuration(channel)
        dataModel.urlAdaptive = dataModel.url
        dataModel.mode = 'play'
        #
        # sometimes title is empty
        if dataModel.title is None:
            dataModel.title = self._extractTrackingTitle(channel)
        #
        startTime = channel.get('start')
        endTime = channel.get('end')
        if dataModel.title is not None and dataModel.title.startswith('Aktuelle Sendung: Tagesthemen') and startTime is not None and endTime is not None:
            dataModel.urlAdaptive = dataModel.urlAdaptive + '?start={}&end={}'.format(startTime, (startTime+1000)) #??
            self.logger.debug('Aktuelle Sendung {}',dataModel.urlAdaptive)
            self.logger.debug('Aktuelle Sendung Times start {} end {}',startTime,endTime)
            dataModel.aired = datetime.datetime.fromtimestamp(startTime).isoformat()
        elif dataModel.title is not None and dataModel.title.startswith('Aktuelle Sendung') and startTime is not None and endTime is not None:
            dataModel.urlAdaptive = dataModel.urlAdaptive + '?start={}&end={}'.format(startTime, endTime)
            self.logger.debug('Aktuelle Sendung Times start {} end {}',startTime,endTime)
            self.logger.debug('Aktuelle Sendung {}',dataModel.urlAdaptive)
            dataModel.aired = datetime.datetime.fromtimestamp(startTime).isoformat()
        #
        return dataModel

    def loadEpisode(self, pUrl):
        self.logger.debug('loadEpisode for {}', pUrl)
        data = self._loadJson(pUrl)
        url = ''
        for mediadata in data.get('fullvideo')[0].get('mediadata'):
            if 'h264s' in mediadata:
                url = mediadata.get('h264s')
            if 'h264m' in mediadata:
                url = mediadata.get('h264m')
            if 'h264l' in mediadata:
                url = mediadata.get('h264l')
            if 'h264xl' in mediadata:
                url = mediadata.get('h264xl')
            if 'podcastvideom' in mediadata:
                url = mediadata.get('podcastvideom')
            if 'adaptivestreaming' in mediadata:
                url = mediadata.get('adaptivestreaming')
        self.logger.debug('loadEpisode resolved to {}', url)
        return url


    def loadShows(self):
        #
        self.logger.debug('loadShows')
        # load all top show urls to have the index page for all episodes
        data = self._loadJson(self.URL_NEWS)
        return self._mapEntries(data.get('news'), self._newsToModel)

    def _newsToModel(self, entry):
        """ Video of the news, None for other types or without video """
        if entry.get('type') != 'video':
            return None
        dataModel = Params()
        dataModel.channel = 'ARD'
        dataModel.id = entry.get('sophoraId')
        dataModel.title = entry.get('title')
        dataModel.aired = self._extractDate(entry)
        dataModel.url = self._extractVideo(entry)
        if not dataModel.url:
            return None
        dataModel.image = self._extractImage(entry)
        dataModel.duration = self._extractDuration(entry)
        self.logger.debug('add image for {} {}',dataModel.title,dataModel.image)
        return dataModel

    def loadBroadcasts(self, pUrl):
        #
        resultArray = []
        #
        self.logger.debug('loadBroadcasts')
        data = self._loadJson(pUrl)
        data = data.get('latestBroadcastsPerType')
        for entry in data:
            dataModel = Params()
            dataModel.channel = 'ARD'
            dataModel.id = entry.get('sophoraId')
            dataModel.title = entry.get('broadcastTitle')
            dataModel.aired = entry.get('broadcastDate')[0:19]
            if entry.get('images') and entry.get('images')[0].get('variants'):
                allImages = entry.get('images') and entry.get('images')[0].get('variants')
                #self.logger.debug('allImages {}',allImages)
                for i in allImages:
                    self.logger.debug('allImages element {}',i)
                    if 'gross16x9' in i:
                        dataModel.image = i.get('gross16x9')
                    if 'videowebl' in i:
                        dataModel.image = i.get('videowebl')
            dataModel.url = entry.get('details')
            if dataModel.url.startswith('http:'):
                dataModel.url = dataModel.url.replace('http://','https://')
            #
            resultArray.append(dataModel)
            #
        return resultArray

    def loadArchive(self, pDate):
        """
        Broadcasts of a day from the archive page

        Args:
            pDate(str): day 'YYYY-MM-DD'

        Returns:
            list: Params (aired in epoch seconds), entries without video are skipped
        """
        self.logger.debug('loadArchive {}', pDate)
        page = self._loadText(self.URL_ARCHIVE.format(pDate))
        return self._mapEntries(self._archiveMediaCollections(page), self._archiveToModel)

    def _archiveMediaCollections(self, pPage):
        """ The media collections (mc) in the data-v attributes of the archive page """
        result = []
        for raw in self.ARCHIVE_DATA.findall(pPage):
            try:
                data = json.loads(unescape(raw))
            except ValueError:
                continue  # no json
            if isinstance(data, dict) and isinstance(data.get('mc'), dict):
                result.append(data.get('mc'))
        return result

    def _archiveToModel(self, pMc):
        """ Entry of the archive from a media collection, None without video """
        url = pyUtils.extractJsonValue(pMc, 'streams', 0, 'media', -1, 'url')
        if not url:
            return None
        meta = pMc.get('meta') or {}
        dataModel = Params()
        dataModel.channel = 'ARD'
        dataModel.id = meta.get('title')
        dataModel.title = meta.get('title')
        dataModel.aired = self._epoch(meta.get('broadcastedOnDateTime'))
        dataModel.url = url
        image = pyUtils.extractJsonValue(meta, 'images', 0, 'url')
        dataModel.image = image.replace('{size}', '1x1-small').replace('{width}', '512') if image else ''
        dataModel.duration = pyUtils.extractJsonValue(pMc, 'pluginData', 'trackingAgf@all', 'clipData', 'length')
        self.logger.debug('entry {}', dataModel)
        return dataModel

    def _epoch(self, pTimestamp):
        """ Epoch seconds of a time with offset ('+0000', '+01:00', 'Z'), None if missing or invalid """
        if not pTimestamp:
            return None
        try:
            return pyUtils.epoch_from_timestamp(pTimestamp, self.ARCHIVE_TIME)
        except ValueError:
            self.logger.debug('invalid time {}', pTimestamp)
            return None

    def _extractDate(self, rootElement):
        dt = '1970-01-01 00:00:00'
        if rootElement.get('date') is not None and len(rootElement.get('date')) > 0:
          dt = rootElement.get('date')[0:19].replace('T', ' ')
        return dt

    def _extractImage(self, rootElement):
        self.logger.debug('_extractImage from {}',rootElement)
        image = ''
        if rootElement.get('teaserImage') is not None:
            if rootElement.get('teaserImage').get('imageVariants') is not None:
                if rootElement.get('teaserImage').get('imageVariants').get('16x9-512') is not None:
                    image = rootElement.get('teaserImage').get('imageVariants').get('16x9-512')
                elif len(list(rootElement.get('teaserImage').get('imageVariants').keys())) > 0:
                    imageKey = list(rootElement.get('teaserImage').get('imageVariants').keys())[-1]
                    image = rootElement.get('teaserImage').get('imageVariants').get(imageKey)
        self.logger.debug('_extractImage found {}', image)
        return image

    def _extractVideo(self, rootElement):
        """ Url of the adaptive stream, '' without (before: an image url, or AttributeError without teaserImage) """
        self.logger.debug('_extractVideo from {}', rootElement)
        videourl = pyUtils.extractJsonValue(rootElement, 'streams', 'adaptivestreaming') or ''
        self.logger.debug('_extractVideo found {}', videourl)
        return videourl

    def _extractTrackingTitle(self, rootElement):
        self.logger.debug('_extractTrackingTitle from {}', rootElement)
        altTitle = 'UNK'
        if rootElement.get('tracking') is not None:
            if len(rootElement.get('tracking')) > 1:
                if rootElement.get('tracking')[1].get('title') is not None:
                    altTitle = rootElement.get('tracking')[1].get('title')
                    self.logger.debug('_extractTrackingTitle found {}', altTitle)
        return altTitle

    def _extractDuration(self, rootElement):
        self.logger.debug('_extractDuration from {}', rootElement)
        duration = 0;
        if rootElement.get('tracking') is not None:
            if len(rootElement.get('tracking')) > 1:
                if rootElement.get('tracking')[1].get('length') is not None:
                    duration = int(rootElement.get('tracking')[1].get('length'))
                    self.logger.debug('_extractDuration found {}', duration)
        return duration
