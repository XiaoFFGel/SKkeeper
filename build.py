#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# SKkeeper 插件打包脚本

import os
import shutil
import sys
import zipfile

# 获取到当前脚本所在目录
script_dir = os.path.dirname(os.path.abspath(__file__))

# 打包目录
build_dir = os.path.join(script_dir, 'build')

# 创建打包目录
if not os.path.exists(build_dir):
    os.makedirs(build_dir)

# 打包插件，将__init__.py文件打包到 build/SKkeeper目录
addon_dir = os.path.join(build_dir, 'SKkeeper')
if not os.path.exists(addon_dir):
    os.makedirs(addon_dir)

# 将__init__.py文件复制到 build/SKkeeper目录
init_file = os.path.join(script_dir, '__init__.py')
shutil.copyfile(init_file, os.path.join(addon_dir, '__init__.py'))

# 打包插件目录到 build/SKkeeper.zip
with zipfile.ZipFile(os.path.join(build_dir, 'SKkeeper.zip'), 'w') as zip:
    shutil.make_archive(os.path.join(build_dir, 'SKkeeper'), 'zip',
                        root_dir=build_dir, base_dir='SKkeeper')



