# filepath: src/tools/visualizer.py (标准化可视化图表落盘与美化引擎)
import os
import matplotlib.pyplot as plt

def save_standard_plot(fig, filename: str) -> str:
    output_dir = "data"
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    if not filename.lower().endswith(('.png', '.jpg', '.jpeg')):
        filename += '.png'
        
    file_path = os.path.join(output_dir, filename)
    
    try:
        # 1. 强制注入 Times New Roman (英) + 自动回退 (中)
        plt.rcParams['font.family'] = ['Times New Roman', 'SimHei', 'PingFang SC', 'Microsoft YaHei', 'sans-serif']
        
        # 2. 优化物理尺寸，使其在网页双列布局中极度清晰
        if fig.get_figwidth() < 7 or fig.get_figheight() < 4.5:
            fig.set_size_inches(8, 5)
            
        for ax in fig.axes:
            if ax.has_data():
                ax.grid(True, linestyle='--', alpha=0.6, zorder=0)
            
            xticklabels = ax.get_xticklabels()
            if xticklabels:
                labels_text = [label.get_text() for label in xticklabels]
                max_len = max([len(text) for text in labels_text] + [0])
                num_labels = len(labels_text)
                
                if num_labels > 8 or (num_labels > 5 and max_len > 10) or max_len > 15:
                    plt.setp(xticklabels, rotation=45, ha="right", rotation_mode="anchor")
                else:
                    plt.setp(xticklabels, rotation=0, ha="center")
            
            # 提升图形元素的层级
            for line in ax.lines:
                line.set_zorder(3)
            for patch in ax.patches:
                patch.set_zorder(3)

        fig.tight_layout()
        
        # 3. 强制以 400 DPI 视网膜级高清落盘
        fig.savefig(file_path, dpi=400, bbox_inches='tight')
        plt.close(fig)
        
        return file_path
        
    except Exception as e:
        plt.close(fig)
        raise RuntimeError(f"图表标准化或落盘失败: {str(e)}")