import sys
import os
import numpy as np
import SimpleITK as sitk
import pyvista as pv
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFileDialog, QMessageBox, QGroupBox,
    QFrame
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QCursor
from pyvistaqt import QtInteractor


class CTViewer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("3D CT影像查看器")
        self.setGeometry(100, 100, 1400, 900)
        
        self.ct_image = None
        self.ct_array = None
        self.original_camera_position = None
        self.original_camera_focal_point = None
        self.original_camera_view_up = None
        
        # 鼠标交互相关变量
        self.left_button_pressed = False
        self.last_mouse_pos = None
        
        self.init_ui()
        
    def init_ui(self):
        # 创建中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 创建主布局
        main_layout = QHBoxLayout(central_widget)
        
        # 左侧：3D视图区域
        left_frame = QFrame()
        left_frame.setFrameShape(QFrame.StyledPanel)
        left_layout = QVBoxLayout(left_frame)
        
        # 添加PyVista Qt交互器
        self.plotter = QtInteractor(self)
        left_layout.addWidget(self.plotter.interactor)
        
        # 添加控制按钮
        button_layout = QHBoxLayout()
        
        self.open_button = QPushButton("打开CT影像")
        self.open_button.clicked.connect(self.open_ct_file)
        button_layout.addWidget(self.open_button)
        
        self.reset_button = QPushButton("还原")
        self.reset_button.clicked.connect(self.reset_view)
        button_layout.addWidget(self.reset_button)
        
        left_layout.addLayout(button_layout)
        
        main_layout.addWidget(left_frame, stretch=3)
        
        # 右侧：信息面板
        right_frame = QFrame()
        right_frame.setFrameShape(QFrame.StyledPanel)
        right_layout = QVBoxLayout(right_frame)
        
        # CT信息组
        ct_info_group = QGroupBox("CT影像信息")
        ct_info_layout = QVBoxLayout(ct_info_group)
        
        self.size_label = QLabel("尺寸: 未加载")
        ct_info_layout.addWidget(self.size_label)
        
        self.spacing_label = QLabel("Spacing: 未加载")
        ct_info_layout.addWidget(self.spacing_label)
        
        self.origin_label = QLabel("Origin: 未加载")
        ct_info_layout.addWidget(self.origin_label)
        
        self.direction_label = QLabel("Direction: 未加载")
        ct_info_layout.addWidget(self.direction_label)
        
        self.pixel_type_label = QLabel("像素类型: 未加载")
        ct_info_layout.addWidget(self.pixel_type_label)
        
        right_layout.addWidget(ct_info_group)
        
        # 鼠标位置信息组
        mouse_info_group = QGroupBox("鼠标位置信息")
        mouse_info_layout = QVBoxLayout(mouse_info_group)
        
        self.world_coord_label = QLabel("世界坐标: (0, 0, 0)")
        mouse_info_layout.addWidget(self.world_coord_label)
        
        self.voxel_coord_label = QLabel("体素坐标: (0, 0, 0)")
        mouse_info_layout.addWidget(self.voxel_coord_label)
        
        self.pixel_value_label = QLabel("像素值: 0")
        mouse_info_layout.addWidget(self.pixel_value_label)
        
        self.hint_label = QLabel("提示: 将鼠标移至3D视图上查看信息")
        self.hint_label.setStyleSheet("color: gray; font-style: italic;")
        mouse_info_layout.addWidget(self.hint_label)
        
        right_layout.addWidget(mouse_info_group)
        
        # 添加弹性空间
        right_layout.addStretch()
        
        main_layout.addWidget(right_frame, stretch=1)
        
        # 初始化3D视图
        self.init_3d_view()
        
    def init_3d_view(self):
        # 设置背景色
        self.plotter.set_background('black')
        
        # 添加坐标轴
        self.plotter.add_axes()
        
        # 添加标题
        self.plotter.add_text("3D CT影像查看器", font_size=12)
        
        # 保存初始相机参数
        self.save_camera_state()
        
        # 设置定时器来检查鼠标位置
        self.mouse_timer = QTimer(self)
        self.mouse_timer.timeout.connect(self.check_mouse_position)
        self.mouse_timer.start(100)  # 每100ms检查一次
        
    def check_mouse_position(self):
        # 检查鼠标是否在3D视图上
        if self.ct_array is None:
            return
            
        try:
            # 获取鼠标全局位置
            global_pos = QCursor.pos()
            # 转换为3D视图的局部坐标
            local_pos = self.plotter.interactor.mapFromGlobal(global_pos)
            
            # 检查鼠标是否在3D视图范围内
            rect = self.plotter.interactor.rect()
            if rect.contains(local_pos):
                # 获取VTK交互器
                interactor = self.plotter.interactor.GetRenderWindow().GetInteractor()
                
                # 获取鼠标位置
                x, y = local_pos.x(), local_pos.y()
                
                # 获取渲染器
                renderer = self.plotter.renderer
                
                # 使用picker来获取鼠标下的点
                picker = self.plotter.picker
                picker.Pick(x, y, 0, renderer)
                
                # 获取拾取点
                world_pos = picker.GetPickPosition()
                
                # 更新世界坐标显示
                self.world_coord_label.setText(
                    f"世界坐标: ({world_pos[0]:.2f}, {world_pos[1]:.2f}, {world_pos[2]:.2f})"
                )
                
                # 计算体素坐标
                if self.ct_image is not None:
                    origin = self.ct_image.GetOrigin()
                    spacing = self.ct_image.GetSpacing()
                    size = self.ct_image.GetSize()
                    
                    # 将世界坐标转换为体素坐标
                    voxel_x = int((world_pos[0] - origin[0]) / spacing[0])
                    voxel_y = int((world_pos[1] - origin[1]) / spacing[1])
                    voxel_z = int((world_pos[2] - origin[2]) / spacing[2])
                    
                    # 检查是否在有效范围内
                    if (0 <= voxel_x < size[0] and 
                        0 <= voxel_y < size[1] and 
                        0 <= voxel_z < size[2]):
                        
                        self.voxel_coord_label.setText(
                            f"体素坐标: ({voxel_x}, {voxel_y}, {voxel_z})"
                        )
                        
                        # 获取像素值
                        # 注意：SimpleITK的数组顺序是(z, y, x)
                        pixel_value = self.ct_array[voxel_z, voxel_y, voxel_x]
                        self.pixel_value_label.setText(f"像素值: {pixel_value}")
                    else:
                        self.voxel_coord_label.setText("体素坐标: (超出范围)")
                        self.pixel_value_label.setText("像素值: N/A")
                        
        except Exception as e:
            # 忽略鼠标移动时的错误
            pass
        
    def save_camera_state(self):
        # 保存当前相机状态作为初始状态
        camera = self.plotter.camera
        self.original_camera_position = list(camera.GetPosition())
        self.original_camera_focal_point = list(camera.GetFocalPoint())
        self.original_camera_view_up = list(camera.GetViewUp())
        
    def reset_view(self):
        # 恢复初始相机状态
        if self.original_camera_position is not None:
            camera = self.plotter.camera
            camera.SetPosition(self.original_camera_position)
            camera.SetFocalPoint(self.original_camera_focal_point)
            camera.SetViewUp(self.original_camera_view_up)
            self.plotter.render()
            
    def open_ct_file(self):
        # 打开文件对话框
        file_dialog = QFileDialog()
        file_dialog.setFileMode(QFileDialog.ExistingFile)
        file_dialog.setNameFilter("CT影像文件 (*.nii *.nii.gz *.dcm)")
        
        if file_dialog.exec_():
            file_path = file_dialog.selectedFiles()[0]
            self.load_ct_file(file_path)
            
    def load_ct_file(self, file_path):
        try:
            # 读取CT影像
            self.ct_image = sitk.ReadImage(file_path)
            self.ct_array = sitk.GetArrayFromImage(self.ct_image)
            
            # 更新信息面板
            self.update_info_panel()
            
            # 显示3D影像
            self.display_3d_ct()
            
            # 保存当前相机状态为初始状态
            self.save_camera_state()
            
            QMessageBox.information(self, "成功", "CT影像加载成功！")
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载CT影像失败: {str(e)}")
            
    def update_info_panel(self):
        # 更新尺寸信息
        size = self.ct_image.GetSize()
        self.size_label.setText(f"尺寸: {size[0]} x {size[1]} x {size[2]}")
        
        # 更新Spacing信息
        spacing = self.ct_image.GetSpacing()
        self.spacing_label.setText(f"Spacing: ({spacing[0]:.4f}, {spacing[1]:.4f}, {spacing[2]:.4f})")
        
        # 更新Origin信息
        origin = self.ct_image.GetOrigin()
        self.origin_label.setText(f"Origin: ({origin[0]:.4f}, {origin[1]:.4f}, {origin[2]:.4f})")
        
        # 更新Direction信息
        direction = self.ct_image.GetDirection()
        self.direction_label.setText(f"Direction: {direction[0]:.4f}, {direction[1]:.4f}, {direction[2]:.4f}")
        
        # 更新像素类型
        pixel_type = self.ct_image.GetPixelIDTypeAsString()
        self.pixel_type_label.setText(f"像素类型: {pixel_type}")
        
    def display_3d_ct(self):
        # 清除之前的显示
        self.plotter.clear()
        
        # 重新添加坐标轴
        self.plotter.add_axes()
        
        # 创建3D网格
        # 获取CT数据的基本信息
        spacing = self.ct_image.GetSpacing()
        origin = self.ct_image.GetOrigin()
        
        # SimpleITK的GetArrayFromImage返回的数组形状是(z, y, x)
        # PyVista的ImageData dimensions需要是(x, y, z)
        z_size, y_size, x_size = self.ct_array.shape
        
        # 转换为pyvista的ImageData（旧版本称为UniformGrid）
        grid = pv.ImageData()
        grid.dimensions = (x_size, y_size, z_size)
        grid.spacing = spacing
        grid.origin = origin
        
        # SimpleITK的数组是(z, y, x)顺序，需要转换为(x, y, z)顺序
        # 然后展平为1D数组用于point_data
        # transpose将(z, y, x)转换为(x, y, z)
        ct_array_transposed = self.ct_array.transpose(2, 1, 0)
        
        # 使用point_data存储体素值
        # 对于dimensions为(dx, dy, dz)的ImageData，点的数量是dx * dy * dz
        grid.point_data["values"] = ct_array_transposed.flatten()
        
        # 添加体素显示
        # 使用阈值提取不同密度的组织
        # 这里使用一个简单的体素渲染
        self.plotter.add_volume(grid, cmap="gray", opacity="linear")
        
        # 添加边框
        self.plotter.add_mesh(grid.outline(), color="white", line_width=2)
        
        # 重置相机并保存初始状态
        self.plotter.reset_camera()
        self.save_camera_state()


def main():
    # 设置高DPI支持
    if hasattr(Qt, 'AA_EnableHighDpiScaling'):
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    if hasattr(Qt, 'AA_UseHighDpiPixmaps'):
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    
    app = QApplication(sys.argv)
    viewer = CTViewer()
    viewer.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
