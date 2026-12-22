"""Try the app on the computer as it looks on a small 3.5-inch phone: run this file.

Such a screen is 480 x 640 pixels at 1.5 pixels per dp (Android's size unit),
which is 320 x 427 dp; its status bar takes 24 dp of that. So this opens a window of
480 x 604 pixels with the same density, laid out exactly as on the phone (just bigger).
"""
import os
os.environ['KIVY_METRICS_DENSITY'] = '1.5'
os.environ['PREVIEW_SIZE'] = '480x604'

import main

main.HalachicConverterApp().run()
