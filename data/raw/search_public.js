$(document).ready(function(){
$(window).scroll(function(){

  if($(window).scrollTop()>100 && $("html").width()<600){
    $(".gotop").fadeIn(100);
  }else{
    $(".gotop").fadeOut(100);
  }
})
$(".gotop").click(function(){
  $('html,body').animate({scrollTop:0},300);
})


$(".yinyingceng").click(function(){

  $("html,body").addClass('ovfhidden');
  $(".xiao-ul").animate({left:'0px'},"slow");
  // $(".xiao-ul").hide().css("display","block");
  // $(".zhezhao").show().css({height:$("html").height()});
  $(".zhezhao").show();
})
  $(".zhezhao").click(function(){
    $("html,body").removeClass('ovfhidden');
    $(".xiao-ul").animate({left:'-500px'},"slow");
    $(".zhezhao").hide().css("display","none");
})

})