from carbonkivy.uix.anchorlayout import CAnchorLayout
from carbonkivy.uix.modal import CModal
from kivy.properties import StringProperty


class WindowPreview(CModal):

    source = StringProperty(None, allownone=True)


class ImagePreview(CAnchorLayout):

    source = StringProperty(None, allownone=True)

    def __init__(self, **kwargs) -> None:
        super(ImagePreview, self).__init__(**kwargs)
        self.window_preview = WindowPreview()

    def preview(self, *args):
        if not self.source:
            return
        self.window_preview.source = self.source
        self.window_preview.open()
