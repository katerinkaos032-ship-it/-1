 //选项卡
 $(document).ready(function(){
 	$(".main_nav li").click(function(){
   		$(".main_nav li").eq($(this).index()).addClass("selected").siblings().removeClass("selected");
   		

 	});

	$(function(){
		//source 选择
		var sources = $('input:radio[name=select_nodesearchname]');
		var sourceRadio = $(':checkbox.source');
		sources.click(function(){
			if($(this).val() == 'All' && $(this).attr('checked')) {
				sourceRadio.attr('checked',true);
			}else {
				sourceRadio.attr('checked',false);
			}
		});
		
		sourceRadio.click(function(){
			var flag = true;
			sourceRadio.each(function(){
				if(!$(this).attr('checked')) {
					flag = false;
					return false;
				}
			});
			sources.attr('checked',false);
			if(flag) {
				sources.eq(0).attr('checked',true);
			}else {
				sources.eq(1).attr('checked',true);
			}
		});
		var today=new Date().getFullYear() + '-' 
		+ ((new Date().getMonth() + 1) >= 10?new Date().getMonth() + 1:"0" + (new Date().getMonth() + 1)) + '-' 
		+ (new Date().getDate() >= 10?new Date().getDate():"0" +new Date().getDate()); 
$("#Today").val(today);
});
// 	$(".main_nav li a").mouseover(function(){
// 		$(this).css("color","skyblue");
// 	});
// 	$(".main_nav li a").mouseout(function(){
// 		if($("this").parents("li").hasClass("selected")){
// 			$(this).css("color","#fff");
// 		}else{
// 			$(this).css("color","#20436f");
// 		}
// 	});
 })
 //页码分页
 