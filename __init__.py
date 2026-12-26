##
# GPL 许可证
##
# Blender 插件 | SKkeeper
# 版权所有 (C) 2020  Johannes Rauch
##
# 本程序是自由软件：你可以按照自由软件基金会发布的 GNU 通用公共许可证
# （GNU General Public License）的条款重新分发和/或修改它，
# 许可证版本为第 3 版，或（由你选择）任何更新的版本。
##
# 分发本程序是希望它有用，
# 但不提供任何担保；甚至不包括对适销性或
# 特定用途适用性的默示担保。详情请参阅
# GNU 通用公共许可证。
##
# 你应该已经随本程序收到一份 GNU 通用公共许可证的副本。
# 如果没有，请参阅 <https://www.gnu.org/licenses/>。

from bpy.props import BoolProperty, CollectionProperty
from bpy.types import Operator, PropertyGroup
import bpy
from enum import Enum
import time
bl_info = {
    "name": "SKkeeper",
    "description": "Applies modifiers and keeps shapekeys",
    "author": "Johannes Rauch",
    "version": (1, 8, 3),
    "blender": (2, 80, 3),
    "location": "View3D > Object",
    "doc_url": "https://github.com/smokejohn/SKkeeper",
    "tracker_url": "https://github.com/smokejohn/SKkeeper/issues",
    "category": "Object",
}


class Mode(Enum):
    ALL = 0
    SUBD = 1
    SELECTED = 2

#####################
# 工具函数          #
#####################


def log(msg):
    """ 按如下格式打印到控制台：
        <SKkeeper 时间(HH:MM)> 消息
    """
    t = time.localtime()
    current_time = time.strftime("%H:%M", t)
    print("<SKkeeper {}> {}".format(current_time, (msg)))


def copy_object(obj, times=1, offset=0):
    """ 复制给定的物体，并将其链接到主集合（Collection）"""

    objects = []
    for i in range(0, times):
        copy_obj = obj.copy()
        copy_obj.data = obj.data.copy()
        copy_obj.name = obj.name + "_shapekey_" + str(i+1)
        copy_obj.location.x += offset*(i+1)

        bpy.context.collection.objects.link(copy_obj)
        objects.append(copy_obj)

    return objects


def apply_shapekey(obj, sk_keep):
    """ 删除所有形态键，只保留指定索引的那一个 """

    shapekeys = obj.data.shape_keys.key_blocks

    # 检查索引是否有效
    if sk_keep < 0 or sk_keep > len(shapekeys):
        return

    # 移除所有其他形态键（shapekey）
    for i in reversed(range(0, len(shapekeys))):
        if i != sk_keep:
            obj.shape_key_remove(shapekeys[i])

    # 移除选中的那个形态键，并将其烘焙进物体
    obj.shape_key_remove(shapekeys[0])


def apply_modifiers(obj):
    """ 按顺序应用所有修改器 """
    # 现在改用 object.convert，以规避修改器被禁用时产生的错误

    modifiers = obj.modifiers
    for modifier in modifiers:
        if modifier.type == 'SUBSURF':
            modifier.show_only_control_edges = False

    for o in bpy.context.scene.objects:
        o.select_set(False)

    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.object.convert(target='MESH')


def apply_selected_modifiers(obj, resource_list):
    """ 只对物体应用用户选中的修改器"""

    for entry in resource_list:
        if entry.selected:
            log("Applying modifier {} on object {}".format(entry.name, obj.name))
            apply_modifier(obj, entry.name)


def remove_modifiers(obj):
    """ 移除物体上的所有修改器 """

    for i in reversed(range(0, len(obj.modifiers))):
        modifier = obj.modifiers[i]
        obj.modifiers.remove(modifier)


def apply_subdmod(obj):
    """ 应用细分曲面修改器 """

    # 获取细分曲面（Subdivision Surface）修改器
    modifiers = [mod for mod in obj.modifiers if mod.type == 'SUBSURF']

    for o in bpy.context.scene.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = obj

    modifiers[0].show_only_control_edges = False
    bpy.ops.object.modifier_apply(modifier=modifiers[0].name)


def apply_modifier(obj, modifier_name):
    """ 应用指定的修改器 """

    log("Applying chosen modifier")

    modifier = [mod for mod in obj.modifiers if mod.name == modifier_name][0]

    # 取消全部选择
    for o in bpy.context.scene.objects:
        o.select_set(False)

    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def add_objs_shapekeys(destination, sources):
    """ 接收一组物体，并将它们作为形态键添加到目标物体上 """
    for o in bpy.context.scene.objects:
        o.select_set(False)

    for src in sources:
        src.select_set(True)

    bpy.context.view_layer.objects.active = destination
    bpy.ops.object.join_shapes()


def copy_shapekey_animation(src_data, dst_data):
    """ 把原形态键（Key 数据块）上的动画迁移到重建后的形态键上。

    keep_shapekeys 的流程会先删光形态键、再用 join_shapes 新建一个 Key
    数据块，新 Key 的 animation_data 是空的。这里补上原 Key 上的
    Action（关键帧）、NLA 轨道和驱动器。
    """
    src_keys = src_data.shape_keys
    dst_keys = dst_data.shape_keys
    if src_keys is None or dst_keys is None:
        return

    src_ad = src_keys.animation_data
    if src_ad is None:
        return

    dst_ad = dst_keys.animation_data
    if dst_ad is None:
        dst_ad = dst_keys.animation_data_create()
    if dst_ad is None:
        log("Could not create animation_data on shape keys")
        return

    # 1) 关键帧动画（Action / F-Curve）
    if src_ad.action is not None:
        dst_ad.action = src_ad.action
        # Blender 4.4+ 的分层 Action 需要显式指定槽位（slot）
        src_slot = getattr(src_ad, "action_slot", None)
        if src_slot is not None and hasattr(dst_ad, "action_slot"):
            try:
                dst_ad.action_slot = src_slot
            except Exception as e:
                log("Could not copy action slot: {}".format(str(e)))
        dst_ad.action_blend_type = src_ad.action_blend_type
        dst_ad.action_extrapolation = src_ad.action_extrapolation
        dst_ad.action_influence = src_ad.action_influence

    # 2) NLA 轨道（仅复制关键帧条带，其他类型条带跳过）
    if src_ad.use_nla and len(src_ad.nla_tracks) > 0:
        dst_ad.use_nla = True
        for src_track in src_ad.nla_tracks:
            dst_track = dst_ad.nla_tracks.new()
            dst_track.name = src_track.name
            dst_track.mute = src_track.mute
            dst_track.lock = src_track.lock
            for src_strip in src_track.strips:
                if src_strip.type != 'KEYFRAME' or src_strip.action is None:
                    log("Skipping NLA strip '{}' of type {}".format(
                        src_strip.name, src_strip.type))
                    continue
                try:
                    dst_strip = dst_track.strips.new(
                        src_strip.name, int(src_strip.frame_start), src_strip.action)
                    dst_strip.frame_start = src_strip.frame_start
                    dst_strip.frame_end = src_strip.frame_end
                    dst_strip.action_frame_start = src_strip.action_frame_start
                    dst_strip.action_frame_end = src_strip.action_frame_end
                    dst_strip.repeat = src_strip.repeat
                    dst_strip.scale = src_strip.scale
                    dst_strip.blend_type = src_strip.blend_type
                    dst_strip.extrapolation = src_strip.extrapolation
                    dst_strip.blend_in = src_strip.blend_in
                    dst_strip.blend_out = src_strip.blend_out
                    dst_strip.use_auto_blend = src_strip.use_auto_blend
                    dst_strip.influence = src_strip.influence
                    dst_strip.use_animated_influence = src_strip.use_animated_influence
                    dst_strip.strip_time = src_strip.strip_time
                    dst_strip.use_animated_time = src_strip.use_animated_time
                    dst_strip.mute = src_strip.mute
                    dst_strip.use_reverse = src_strip.use_reverse
                    src_strip_slot = getattr(src_strip, "action_slot", None)
                    if src_strip_slot is not None and hasattr(dst_strip, "action_slot"):
                        dst_strip.action_slot = src_strip_slot
                except Exception as e:
                    log("Failed to copy NLA strip '{}': {}".format(
                        src_strip.name, str(e)))

    # 3) 驱动器
    for src_driver in src_ad.drivers:
        dst_ad.drivers.from_existing(src_driver=src_driver)


def common_validation(self):
    """检查所有操作符中常见的用户错误，并告知用户具体错在哪里"""

    # 守卫子句 | 用户错误

    # 检查选择是否有效
    if not self.obj:
        self.report({'ERROR'}, "No Active object. Please select an object")
        return {'CANCELLED'}

    # 检查物体类型是否有效
    if self.obj.type != 'MESH':
        self.report(
            {'ERROR'}, "Wrong object type. Please select a MESH object")
        return {'CANCELLED'}


def keep_shapekeys(self, mode=Mode.ALL):
    """
    供 Blender 操作符调用的函数：塌缩修改器堆栈并保留形态键。
    mode 参数决定采用哪种执行方式。可用模式与对应的 Blender 操作符
    一致（SUBD、SELECTED、ALL），分别表示只塌缩细分曲面修改器、
    塌缩选中的修改器或塌缩全部修改器。
    """

    # 检查物体是否具有形态键
    has_shapekeys = self.obj.data.shape_keys is not None and len(
        self.obj.data.shape_keys.key_blocks) > 0

    if not has_shapekeys:
        # 如果没有需要保留的形态键，则直接应用修改器
        log("Object {} has no shapekeys, applying modifiers directly".format(self.obj.name))
        if mode == Mode.ALL:
            apply_modifiers(self.obj)
        elif mode == Mode.SUBD:
            apply_subdmod(self.obj)
        elif mode == Mode.SELECTED:
            apply_selected_modifiers(self.obj, self.resource_list)
        return {'FINISHED'}

    shapekey_names = [
        block.name for block in self.obj.data.shape_keys.key_blocks]

    # 记录每个形态键的静态状态：value、滑杆范围、静音、顶点组、相对键指向。
    # 原 Key 数据块稍后会被删除，重建的新键默认 value=0、relative_key=Basis，
    # 这些属性不会自动跟随，必须按名字记下来再写回。
    shapekey_states = {}
    for block in self.obj.data.shape_keys.key_blocks:
        shapekey_states[block.name] = {
            "value": block.value,
            "slider_min": block.slider_min,
            "slider_max": block.slider_max,
            "mute": block.mute,
            "vertex_group": block.vertex_group,
            "relative_key": block.relative_key.name if block.relative_key else None,
        }

    # 创建接收物体，用来容纳所有经修改器处理后塌缩的形态键
    receiver = copy_object(self.obj, times=1, offset=0)[0]
    receiver.name = "shapekey_receiver"
    apply_shapekey(receiver, 0)
    if mode == Mode.ALL:
        apply_modifiers(receiver)
    elif mode == Mode.SUBD:
        apply_subdmod(receiver)
    elif mode == Mode.SELECTED:
        apply_selected_modifiers(receiver, self.resource_list)

    num_shapekeys = len(self.obj.data.shape_keys.key_blocks)

    shapekeys_to_process = len(shapekey_names) - 1
    log("Processing {} shapekeys on {} in mode {}".format(
        shapekeys_to_process, self.obj.name, mode))

    # 为每个形态键创建一个副本，并依次转移到接收物体上
    # 循环从 1 开始，以跳过基础形态键（Basis）
    for shapekey_index in range(1, num_shapekeys):
        log("Processing shapekey {} with name {}".format(
            shapekey_index, shapekey_names[shapekey_index]))

        # 基础物体的副本 / 形态键供体
        shapekey_obj = copy_object(self.obj, times=1, offset=0)[0]
        apply_shapekey(shapekey_obj, shapekey_index)
        if mode == Mode.ALL:
            apply_modifiers(shapekey_obj)
        elif mode == Mode.SUBD:
            apply_subdmod(shapekey_obj)
        elif mode == Mode.SELECTED:
            apply_selected_modifiers(shapekey_obj, self.resource_list)

        # 将该副本作为形态键添加到接收物体
        add_objs_shapekeys(receiver, [shapekey_obj])

        # 检查该形态键能否成功添加
        # （可能因修改器堆栈有问题而失败）
        help_url = "https://github.com/smokejohn/SKkeeper/blob/master/readme.md#troubleshooting-problems"
        if receiver.data.shape_keys is None:
            error_msg = ("IMPOSSIBLE TO TRANSFER SHAPEKEY BECAUSE OF VERTEX COUNT MISMATCH\n\n"
                         "The processed shapekey {} with name {} cannot be transferred.\n"
                         "The shapekey doesn't have the same vertex count as the base after applying modifiers.\n"
                         "This is most likely due to a problematic modifier in your modifier stack (Decimate, Weld)\n\n"
                         "For help on how to fix problems visit: {}).\n\n"
                         "Press UNDO to return to your previous working state."
                         )
            self.report({'ERROR'}, error_msg.format(
                shapekey_index, shapekey_names[shapekey_index], help_url))
            return {'CANCELLED'}

        # 也可能是形态键本身有问题
        num_transferred_keys = len(receiver.data.shape_keys.key_blocks) - 1
        if num_transferred_keys != shapekey_index:
            error_msg = ("IMPOSSIBLE TO TRANSFER SHAPEKEY BECAUSE OF VERTEX COUNT MISMATCH\n\n"
                         "The processed shapekey {} with name {} cannot be transferred.\n"
                         "The shapekey doesn't have the same vertex count as the base after applying modifiers.\n"
                         "For help on how to fix problems visit: {}).\n\n"
                         "Press UNDO to return to your previous working state."
                         )
            self.report({'ERROR'}, error_msg.format(
                shapekey_index, shapekey_names[shapekey_index], help_url))
            return {'CANCELLED'}

        # 恢复形态键的名称
        receiver.data.shape_keys.key_blocks[shapekey_index].name = shapekey_names[shapekey_index]

        # 删除形态键供体及其网格数据块（节省内存）
        mesh_data = shapekey_obj.data
        bpy.data.objects.remove(shapekey_obj)
        bpy.data.meshes.remove(mesh_data)

    # 把记录的静态状态写回重建后的形态键（跳过基础键）
    if receiver.data.shape_keys is not None:
        receiver_keys = list(receiver.data.shape_keys.key_blocks)
        for key_block in receiver_keys[1:]:
            state = shapekey_states.get(key_block.name)
            if state is None:
                continue
            # 先恢复滑杆范围再写 value，避免 value 被默认的 0~1 范围截断
            key_block.slider_min = state["slider_min"]
            key_block.slider_max = state["slider_max"]
            key_block.value = state["value"]
            key_block.mute = state["mute"]
            try:
                key_block.vertex_group = state["vertex_group"]
            except Exception as e:
                log("Could not restore vertex group '{}' on '{}': {}".format(
                    state["vertex_group"], key_block.name, str(e)))

        # 相对键指向放在最后统一按名字映射（可能指向排在后面的键）
        for key_block in receiver_keys[1:]:
            state = shapekey_states.get(key_block.name)
            if state is None or state["relative_key"] is None:
                continue
            rel_block = receiver.data.shape_keys.key_blocks.get(state["relative_key"])
            if rel_block is None:
                log("Relative key '{}' for '{}' not found, keeping Basis".format(
                    state["relative_key"], key_block.name))
            elif rel_block != key_block:
                key_block.relative_key = rel_block

    orig_name = self.obj.name
    orig_data = self.obj.data

    # 迁移形态键上的动画：关键帧 Action、NLA 轨道与驱动器
    # （原 Key 数据块在上面的流程里被删除并重建，动画不会自动跟随）
    if orig_data.shape_keys.animation_data is not None:
        copy_shapekey_animation(orig_data, receiver.data)

        # 如果驱动器的变量目标指向原物体，
        # 就需要把目标重新指向新的接收物体，因为稍后会删除原物体
        if (receiver.data.shape_keys is not None
                and receiver.data.shape_keys.animation_data is not None):
            for fcurve in receiver.data.shape_keys.animation_data.drivers:
                for variable in fcurve.driver.variables:
                    for target in variable.targets:
                        if target.id == self.obj:
                            target.id = receiver

    # 删除原物体及其网格数据
    bpy.data.objects.remove(self.obj)
    bpy.data.meshes.remove(orig_data)

    # 重命名接收物体
    receiver.name = orig_name

    return {'FINISHED'}


def process_multiple_objects(self, context, mode):
    """
    处理多个选中的物体，按指定模式应用修改器
    """
    # 获取所有选中的物体
    selected_objects = [
        obj for obj in context.selected_objects if obj.type == 'MESH']

    if not selected_objects:
        self.report({'ERROR'}, "No mesh objects selected")
        return {'CANCELLED'}

    processed_count = 0
    skipped_count = 0
    error_count = 0

    log("Processing {} objects in mode {}".format(len(selected_objects), mode))

    # 逐个处理选中的物体
    for obj in selected_objects[:]:
        obj_name = obj.name

        # 将其设为活动物体
        context.view_layer.objects.active = obj
        self.obj = obj

        log("Processing object: {}".format(obj_name))

        # 根据模式检查修改器
        if mode == Mode.ALL and len(obj.modifiers) == 0:
            log("Skipping {}: No modifiers".format(obj_name))
            skipped_count += 1
            continue

        if mode == Mode.SUBD:
            subd = [mod for mod in obj.modifiers if mod.type == 'SUBSURF']
            if len(subd) == 0:
                log("Skipping {}: No subdivision modifiers".format(obj_name))
                skipped_count += 1
                continue

        # “选定修改器”模式下需要填充资源列表
        if mode == Mode.SELECTED:
            # 因为绕过了 invoke()，所以需要在这里
            # 填充 resource_list
            self.resource_list.clear()
            for mod in obj.modifiers:
                entry = self.resource_list.add()
                entry.name = mod.name
                entry.selected = True  # 批量处理时默认全部选中

        # 处理该物体
        try:
            result = keep_shapekeys(self, mode=mode)
            if result == {'CANCELLED'}:
                log("Error processing {}".format(obj_name))
                error_count += 1
            else:
                log("Successfully processed {}".format(obj_name))
                processed_count += 1
        except Exception as e:
            log("Exception processing {}: {}".format(obj_name, str(e)))
            error_count += 1

    # 汇报结果
    if processed_count > 0:
        message = "Applied modifiers on {} objects".format(processed_count)
        if skipped_count > 0:
            message += ", skipped {} objects".format(skipped_count)
        if error_count > 0:
            message += ", encountered errors on {} objects".format(error_count)
        self.report({'INFO'}, message)
    else:
        if error_count > 0:
            self.report(
                {'ERROR'}, "Failed to process any objects, encountered {} errors".format(error_count))
        else:
            self.report({'WARNING'}, "No valid objects processed")

    if processed_count > 0:
        return {'FINISHED'}
    else:
        return {'CANCELLED'}

#####################
# BLENDER 操作符    #
#####################


class SK_TYPE_Resource(PropertyGroup):
    selected: BoolProperty(name="Selected", default=False)


class SK_OT_apply_mods_SK(Operator):
    """ 应用修改器并保留形态键 """

    bl_idname = "sk.apply_mods_sk"
    bl_label = "Apply All Modifiers (Keep Shapekeys)"
    bl_options = {'REGISTER', 'UNDO'}

    def validate_input(self, obj):
        if common_validation(self) == {'CANCELLED'}:
            return {'CANCELLED'}

        # 检查是否存在修改器
        if len(self.obj.modifiers) == 0:
            self.report(
                {'ERROR'}, "The selected object doesn't have any modifiers")
            return {'CANCELLED'}

    def execute(self, context):
        # 检查是否选中了多个物体
        if len(context.selected_objects) > 1:
            return process_multiple_objects(self, context, Mode.ALL)

        # 单物体处理逻辑
        self.obj = context.active_object

        # 若选中的物体无效则退出
        if self.validate_input(self.obj) == {'CANCELLED'}:
            return {'CANCELLED'}

        return keep_shapekeys(self, mode=Mode.ALL)


class SK_OT_apply_subd_SK(Operator):
    """ 应用修改器并保留形态键 """

    bl_idname = "sk.apply_subd_sk"
    bl_label = "Apply All Subdivision (Keep Shapekeys)"
    bl_options = {'REGISTER', 'UNDO'}

    def validate_input(self, obj):
        if common_validation(self) == {'CANCELLED'}:
            return {'CANCELLED'}

        # 检查是否存在细分曲面修改器
        subd = [mod for mod in self.obj.modifiers if mod.type == 'SUBSURF']
        if len(subd) == 0:
            self.report(
                {'ERROR'}, "The selected object doesn't have any subdivision surface modifiers")
            return {'CANCELLED'}

    def execute(self, context):
        # 检查是否选中了多个物体
        if len(context.selected_objects) > 1:
            return process_multiple_objects(self, context, Mode.SUBD)

        # 单物体处理逻辑
        self.obj = context.active_object

        # 若选中的物体无效则退出
        if self.validate_input(self.obj) == {'CANCELLED'}:
            return {'CANCELLED'}

        return keep_shapekeys(self, mode=Mode.SUBD)


class SK_OT_apply_mods_choice_SK(Operator):
    """ 应用修改器并保留形态键 """

    bl_idname = "sk.apply_mods_choice_sk"
    bl_label = "Apply Chosen Modifiers (Keep Shapekeys)"
    bl_options = {'REGISTER', 'UNDO'}

    resource_list: CollectionProperty(
        name="Modifier List", type=SK_TYPE_Resource)

    def invoke(self, context, event):
        self.obj = context.active_object

        # 先处理多选的情况
        if len(context.selected_objects) > 1:
            # 多物体时跳过 common_validation，因为它会按物体逐个处理
            # 询问用户是否要处理所有选中的物体，
            # 并默认选中全部修改器
            return context.window_manager.invoke_props_dialog(self, width=350)

        # 单物体的校验
        if common_validation(self) == {'CANCELLED'}:
            return {'CANCELLED'}

        # 检查是否存在修改器
        if len(self.obj.modifiers) == 0:
            self.report(
                {'ERROR'}, "The selected object doesn't have any modifiers")
            return {'CANCELLED'}

        # 单物体时走常规流程：
        # 填充 resource_list
        self.resource_list.clear()
        for mod in self.obj.modifiers:
            entry = self.resource_list.add()
            entry.name = mod.name

        # 显示浮动界面
        return context.window_manager.invoke_props_dialog(self, width=350)

    def execute(self, context):
        # 检查是否选中了多个物体
        if len(context.selected_objects) > 1:
            return process_multiple_objects(self, context, Mode.SELECTED)

        # 单物体处理逻辑
        return keep_shapekeys(self, mode=Mode.SELECTED)

    def draw(self, context):
        """ 绘制资源选择界面 """

        layout = self.layout

        # 如果选中了多个物体，则显示不同的界面
        if len(context.selected_objects) > 1:
            layout.label(text="Process {} selected objects?".format(
                len(context.selected_objects)))
            layout.label(text="All modifiers will be applied for each object")
            return

        # 单物体的常规界面
        obj = context.active_object
        layout.label(text="Select modifiers to apply on {}".format(obj.name))
        col = layout.column(align=True)
        for entry in self.resource_list:
            row = col.row()
            row.prop(entry, 'selected', text=entry.name)


classes = (
    SK_TYPE_Resource,
    SK_OT_apply_mods_SK,
    SK_OT_apply_subd_SK,
    SK_OT_apply_mods_choice_SK
)


def modifier_panel(self, context):
    layout = self.layout
    layout.separator()
    layout.operator("sk.apply_mods_sk")
    layout.operator("sk.apply_subd_sk")
    layout.operator("sk.apply_mods_choice_sk")


def register():
    from bpy.utils import register_class
    for cls in classes:
        register_class(cls)

    log("Registered SKKeeper addon")
    bpy.types.VIEW3D_MT_object.append(modifier_panel)


def unregister():
    from bpy.utils import unregister_class
    for cls in classes:
        unregister_class(cls)

    log("Unregistered SKKeeper addon")
    bpy.types.VIEW3D_MT_object.remove(modifier_panel)
